import redis
import os
import json
from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

try:
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
except Exception as e:
    print(f"Error connecting to Redis: {e}")
    redis_client = None

def get_cached_response(key: str):
    if redis_client:
        return redis_client.get(key)
    return None

def set_cached_response(key: str, value: str, expire: int = 3600):
    if redis_client:
        redis_client.set(key, value, ex=expire)
