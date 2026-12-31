"""Serve a local, verified selector adapter on loopback. No unrestricted text generation."""

import argparse
import json
import os
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import FastAPI, HTTPException

from .finetune import weight_manifest
from .local import selector_messages
from .prepare import file_digest


def verify(base, run):
    config = json.loads((run / "run.json").read_text(encoding="utf-8"))
    metrics = json.loads((run / "metrics.json").read_text(encoding="utf-8"))
    if config["settings"]["task"] == "qa":
        raise ValueError("Train a selector or mixed adapter for evidence ranking.")
    if weight_manifest(base) != config["weights"]:
        raise ValueError("Base model or tokenizer changed since training.")
    if file_digest(run / "adapter" / "adapter_model.safetensors") != metrics["adapter_sha256"]:
        raise ValueError("Adapter checksum mismatch.")
    if file_digest(run / "adapter" / "adapter_config.json") != metrics["adapter_config_sha256"]:
        raise ValueError("Adapter configuration checksum mismatch.")
    return config["settings"]["context"]


def service(base, run, model_name):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    context = verify(base, run)
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True, trust_remote_code=False)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    root = AutoModelForCausalLM.from_pretrained(
        base,
        trust_remote_code=False,
        local_files_only=True,
        use_safetensors=True,
        dtype=dtype,
    )
    model = (
        PeftModel.from_pretrained(
            root, str(run / "adapter"), local_files_only=True, is_trainable=False
        )
        .to(device)
        .eval()
    )
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    lock = BoundedSemaphore(1)

    @app.post("/v1/chat/completions")
    def rank(payload: dict):
        try:
            assert_request(payload, model_name)
            messages = payload["messages"]
            request = json.loads(messages[1]["content"])
            choices = len(request["passages"])
            prompts = tokenizer.apply_chat_template(
                messages, tokenize=True, add_generation_prompt=True, return_tensors="pt"
            )
            if prompts.shape[-1] + 5 > context:
                raise ValueError("Sequence too long")
        except (KeyError, TypeError, IndexError, ValueError) as exc:
            raise HTTPException(422, "Invalid selection request.") from exc
        if not lock.acquire(blocking=False):
            raise HTTPException(429, "Selector occupied.")
        try:
            with torch.inference_mode():
                output = model.generate(
                    prompts.to(device),
                    attention_mask=torch.ones_like(prompts, device=device),
                    max_new_tokens=5,
                    do_sample=False,
                    pad_token_id=tokenizer.eos_token_id,
                )
            text = tokenizer.decode(
                output[0, prompts.shape[-1] :], skip_special_tokens=True
            ).strip()
            if text not in {str(i) for i in range(choices + 1)}:
                raise HTTPException(503, "Invalid selector response.")
            return {"choices": [{"message": {"role": "assistant", "content": text}}]}
        finally:
            lock.release()

    return app


def assert_request(payload, name):
    if payload["model"] != name or len(payload["messages"]) != 2:
        raise ValueError("Wrong model or message count.")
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
        if choice["number"] != j or set(choice) != {"number", "title", "passage"}:
            raise ValueError("Malformed choice.")
        if not all(isinstance(choice[field], str) for field in ("title", "passage")):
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
