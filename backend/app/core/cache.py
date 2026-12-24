"""
Redis caching utilities for API responses and computational results.
Provides decorators and utilities for caching expensive operations.
"""
import hashlib
import json
from functools import wraps
from typing import Any, Callable, Optional

import redis

from app.core.config import settings

# Initialize Redis client
_redis_client: Optional[redis.Redis] = None


def get_redis_client() -> redis.Redis:
    """Get or create Redis client instance."""
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
    return _redis_client


def generate_cache_key(prefix: str, *args, **kwargs) -> str:
    """
    Generate a cache key from function arguments.

    Args:
        prefix: Cache key prefix (e.g., "simulation:ins_drift")
        *args: Positional arguments to hash
        **kwargs: Keyword arguments to hash

    Returns:
        Cache key string
    """
    # Create a stable string representation of arguments
    key_parts = [str(arg) for arg in args]
    key_parts.extend(f"{k}={v}" for k, v in sorted(kwargs.items()))
    key_str = ":".join(key_parts)

    # Hash the arguments for consistent key length
    key_hash = hashlib.md5(key_str.encode()).hexdigest()[:16]

    return f"{prefix}:{key_hash}"


def cache_response(
    prefix: str,
    ttl: int = 3600,
    key_func: Optional[Callable] = None
):
    """
    Decorator to cache function responses in Redis.

    Args:
        prefix: Cache key prefix
        ttl: Time to live in seconds (default: 1 hour)
        key_func: Optional function to generate custom cache key

    Usage:
        @cache_response("simulation:ins_drift", ttl=300)
        async def run_simulation(config: dict):
            # ... expensive computation
            return results
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # Generate cache key
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                cache_key = generate_cache_key(prefix, *args, **kwargs)

            # Try to get from cache
            try:
                redis_client = get_redis_client()
                cached_data = redis_client.get(cache_key)

                if cached_data:
                    return json.loads(cached_data)
            except (redis.RedisError, json.JSONDecodeError) as e:
                # Cache miss or error - continue to compute
                pass

            # Compute result
            result = await func(*args, **kwargs)

            # Store in cache
            try:
                redis_client = get_redis_client()
                redis_client.setex(
                    cache_key,
                    ttl,
                    json.dumps(result, default=str)
                )
            except (redis.RedisError, TypeError) as e:
                # Cache write failed - return result anyway
                pass

            return result

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            # Generate cache key
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                cache_key = generate_cache_key(prefix, *args, **kwargs)

            # Try to get from cache
            try:
                redis_client = get_redis_client()
                cached_data = redis_client.get(cache_key)

                if cached_data:
                    return json.loads(cached_data)
            except (redis.RedisError, json.JSONDecodeError) as e:
                # Cache miss or error - continue to compute
                pass

            # Compute result
            result = func(*args, **kwargs)

            # Store in cache
            try:
                redis_client = get_redis_client()
                redis_client.setex(
                    cache_key,
                    ttl,
                    json.dumps(result, default=str)
                )
            except (redis.RedisError, TypeError) as e:
                # Cache write failed - return result anyway
                pass

            return result

        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


def invalidate_cache(pattern: str) -> int:
    """
    Invalidate cache keys matching a pattern.

    Args:
        pattern: Redis key pattern (e.g., "simulation:*")

    Returns:
        Number of keys deleted
    """
    try:
        redis_client = get_redis_client()
        keys = redis_client.keys(pattern)
        if keys:
            return redis_client.delete(*keys)
        return 0
    except redis.RedisError:
        return 0


def set_cache(key: str, value: Any, ttl: int = 3600) -> bool:
    """
    Set a cache value directly.

    Args:
        key: Cache key
        value: Value to cache (will be JSON serialized)
        ttl: Time to live in seconds

    Returns:
        True if successful, False otherwise
    """
    try:
        redis_client = get_redis_client()
        redis_client.setex(key, ttl, json.dumps(value, default=str))
        return True
    except (redis.RedisError, TypeError):
        return False


def get_cache(key: str) -> Optional[Any]:
    """
    Get a cache value directly.

    Args:
        key: Cache key

    Returns:
        Cached value or None if not found
    """
    try:
        redis_client = get_redis_client()
        cached_data = redis_client.get(key)
        if cached_data:
            return json.loads(cached_data)
        return None
    except (redis.RedisError, json.JSONDecodeError):
        return None


def health_check() -> bool:
    """
    Check Redis connection health.

    Returns:
        True if Redis is accessible, False otherwise
    """
    try:
        redis_client = get_redis_client()
        redis_client.ping()
        return True
    except redis.RedisError:
        return False
