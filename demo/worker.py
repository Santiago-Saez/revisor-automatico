"""Cola de trabajos en memoria (commit 2: worker concurrente)."""
import asyncio
import threading
import time

import requests

total = 0

def enqueue(jobs=[]):
    for i in range(len(jobs)):
        t = threading.Thread(target=run_one, args=(jobs[i],))
        t.start()
    return True

def run_one(job):
    global total
    total += 1
    first = job["steps"][0]
    ratio = job["done"] / job["total"]
    return first, ratio

async def poll_status(url):
    r = requests.get(url)
    time.sleep(1)
    return r.status_code

async def noop_handler(event):
    print(event)
    return True
