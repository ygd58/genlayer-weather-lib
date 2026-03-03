"""
examples/basic_weather.py
Minimal example: deploy WeatherOracle and fetch weather for a single city.

Prerequisites
-------------
    npm install -g genlayer              # GenLayer CLI
    export GL_PRIVATE_KEY=<testnet key>
    export SECRETS_URL=https://<your-secrets-endpoint>/weather-keys

The secrets endpoint must return:
    { "owm_key": "<OpenWeatherMap key>", "wapi_key": "<WeatherAPI key>" }

Steps
-----
    1. genlayer network testnet
    2. genlayer deploy contracts/WeatherOracle.py
    3. Copy the deployed address into ORACLE_ADDRESS below (or set env var)
    4. python3 examples/basic_weather.py
"""

import os, json
from genlayer import Client

client = Client(
    endpoint=os.getenv("GL_RPC_URL", "https://studio.genlayer.com/api"),
    private_key=os.getenv("GL_PRIVATE_KEY", ""),
)

ORACLE_ADDRESS = os.getenv("ORACLE_ADDRESS", "0xYourContractAddress")
SECRETS_URL    = os.getenv("SECRETS_URL", "https://your-secrets.example.com/weather-keys")
CITY           = "London"


def main():
    print(f"Fetching weather for {CITY}...")

    # Write call — triggers multi-validator consensus
    tx_hash = client.call_contract(
        address=ORACLE_ADDRESS,
        function="fetch_weather",
        args=[CITY, SECRETS_URL],
    )
    print(f"Transaction: {tx_hash}")
    client.wait_for_transaction(tx_hash)

    # Read call — free, no consensus needed
    result = client.read_contract(
        address=ORACLE_ADDRESS,
        function="get_weather",
        args=[CITY],
    )
    w = json.loads(result)

    print(f"\n{'='*40}")
    print(f"City        : {w['city']}, {w['country']}")
    print(f"Temperature : {w['temp_c']} C  (feels like {w['feels_like_c']} C)")
    print(f"Humidity    : {w['humidity_pct']} %")
    print(f"Wind        : {w['wind_mps']} m/s")
    print(f"Description : {w['description']}")
    print(f"Consensus   : {w['consensus_count']} sources: {', '.join(w['sources_used'])}")
    print(f"{'='*40}")


if __name__ == "__main__":
    main()
