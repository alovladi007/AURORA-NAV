"""Serve a local, verified selector adapter on loopback. No unrestricted text generation."""

import argparse
import json
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import FastAPI, HTTPException

from .finetune import model_prompt, offline, prompt_tokens, validate_chat, weight_manifest
from .local import SELECTOR_TOKENS, selector_messages
from .prepare import file_digest


def verified_run(base, run, *, selector_only=False):
    config = json.loads((run / "run.json").read_text(encoding="utf-8"))
    metrics = json.loads((run / "metrics.json").read_text(encoding="utf-8"))
    if config.get("format", 1) >= 2 or "run_sha256" in metrics:
        if metrics.get("run_sha256") != file_digest(run / "run.json"):
            raise ValueError("Run metadata checksum mismatch.")
    if config["settings"]["task"] not in ("qa", "selector", "all"):
        raise ValueError("Unknown adapter task.")
    if selector_only and config["settings"]["task"] == "qa":
        raise ValueError("Train a selector or mixed adapter for evidence ranking.")
    if weight_manifest(base) != config["weights"]:
        raise ValueError("Base model or tokenizer changed since training.")
    if file_digest(run / "adapter" / "adapter_model.safetensors") != metrics["adapter_sha256"]:
        raise ValueError("Adapter checksum mismatch.")
    if file_digest(run / "adapter" / "adapter_config.json") != metrics["adapter_config_sha256"]:
        raise ValueError("Adapter configuration checksum mismatch.")
    return config, metrics


def verify(base, run):
    config, _ = verified_run(base, run, selector_only=True)
    return config["settings"]["context"]


@dataclass(frozen=True)
class Prediction:
    text: str
    finish: str


def decode_prediction(tokens, tokenizer, eos):
    # A prefix such as "1" followed by a token-limit stop is not a complete
    # selection. Never strip unexpected special tokens into a valid answer.
    if not tokens or tokens[-1] not in eos:
        return Prediction("", "limit")
    text = tokenizer.decode(
        tokens[:-1], skip_special_tokens=False, clean_up_tokenization_spaces=False
    )
    return Prediction(text.strip(), "eos")


def selector_answer(prediction, choices):
    if prediction.finish == "eos" and prediction.text in {str(i) for i in range(choices + 1)}:
        return prediction.text
    return None


class LocalModel:
    """One frozen model, shared by local serving and paired offline evaluation."""

    def __init__(self, base, run, context):
        offline()
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(
            base, local_files_only=True, trust_remote_code=False
        )
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.dtype = torch.float32
        if self.device == "cuda":
            self.dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        root = AutoModelForCausalLM.from_pretrained(
            base,
            trust_remote_code=False,
            local_files_only=True,
            use_safetensors=True,
            dtype=self.dtype,
            low_cpu_mem_usage=True,
        )
        if not 0 < context <= root.config.max_position_embeddings:
            raise ValueError("Invalid inference context for this base model.")
        self.context = context
        eos = root.generation_config.eos_token_id
        stops = eos if isinstance(eos, list) else [eos]
        self.eos = sorted({i for i in [*stops, self.tokenizer.eos_token_id] if i is not None})
        if not self.eos:
            raise ValueError("Missing generation stop token.")
        self.model = (
            PeftModel.from_pretrained(
                root, str(run / "adapter"), local_files_only=True, is_trainable=False
            )
            .to(self.device)
            .eval()
        )

    def generate(self, prefix, budget, *, base=False):
        import torch

        if budget <= 0 or len(prefix) + budget > self.context:
            return Prediction("", "context")
        batch = torch.tensor([prefix], dtype=torch.long, device=self.device)
        with torch.inference_mode(), self.model.disable_adapter() if base else nullcontext():
            output = self.model.generate(
                batch,
                attention_mask=torch.ones_like(batch),
                max_new_tokens=budget,
                do_sample=False,
                num_beams=1,
                num_return_sequences=1,
                top_p=None,
                top_k=None,
                temperature=None,
                return_dict_in_generate=False,
                eos_token_id=self.eos,
                pad_token_id=self.eos[0],
            )
        return decode_prediction(output[0, len(prefix) :].tolist(), self.tokenizer, self.eos)


def service(base, run, model_name):
    config, _ = verified_run(base, run, selector_only=True)
    context = config["settings"]["context"]
    hide_titles = config["settings"].get("hide_titles", False)
    model = LocalModel(base, run, context)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    lock = BoundedSemaphore(1)

    @app.post("/v1/chat/completions")
    def rank(payload: dict):
        try:
            assert_request(payload, model_name)
            messages = payload["messages"]
            request = json.loads(messages[1]["content"])
            choices = len(request["passages"])
            prefix = prompt_tokens(model_prompt(messages, hide_titles), model.tokenizer)
            if len(prefix) + SELECTOR_TOKENS > context:
                raise ValueError("Sequence too long")
        except (KeyError, TypeError, IndexError, ValueError) as exc:
            raise HTTPException(422, "Invalid selection request.") from exc
        if not lock.acquire(blocking=False):
            raise HTTPException(429, "Selector occupied.")
        try:
            text = selector_answer(model.generate(prefix, SELECTOR_TOKENS), choices)
            if text is None:
                raise HTTPException(503, "Invalid selector response.")
            return {"choices": [{"message": {"role": "assistant", "content": text}}]}
        finally:
            lock.release()

    return app


def assert_request(payload, name):
    if payload["model"] != name:
        raise ValueError("Wrong model or message count.")
    validate_chat(payload["messages"], ("system", "user"))
    body = payload["messages"][1]["content"]
    if len(body) > 32_768:
        raise ValueError("Oversized request.")
    obj = json.loads(body)
    choices, question = obj["passages"], obj["question"]
    if not isinstance(choices, list) or not 1 <= len(choices) <= 5:
        raise ValueError("Invalid choices.")
    if not isinstance(question, str) or not 3 <= len(question) <= 400:
        raise ValueError("Invalid question.")
    for j, choice in enumerate(choices, start=1):
        if (
            type(choice["number"]) is not int
            or choice["number"] != j
            or set(choice) != {"number", "title", "passage"}
        ):
            raise ValueError("Malformed choice.")
        if not all(
            isinstance(choice[field], str) and choice[field].strip()
            for field in ("title", "passage")
        ):
            raise ValueError("Malformed evidence.")
    if selector_messages(question, choices) != payload["messages"]:
        raise ValueError("Invalid selector format.")


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--name", default="geoantilles-selector")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    uvicorn.run(service(args.base, args.run, args.name), host="127.0.0.1", port=args.port)
