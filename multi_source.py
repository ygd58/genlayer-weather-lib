"""
examples/multi_source.py
Compare raw readings from all three weather sources before consensus.
Useful for debugging or auditing source reliability.
"""

import os, json
from genlayer import Client

client = Client(
    rpc_url=os.getenv("GL_RPC_URL", "https://studio.genlayer.com/api"),
    private_key=os.getenv("GL_PRIVATE_KEY", ""),
)

AGGREGATOR_ADDRESS = os.getenv("AGGREGATOR_ADDRESS", "0xYourAggregatorAddress")
SECRETS_URL        = os.getenv("SECRETS_URL", "https://example.com/weather-keys")
CITIES             = ["London", "Tokyo", "New+York", "Ankara"]


def compare_sources():
    print(f"{'City':<15} {'Temp':>6} {'Humidity':>10} {'Wind':>8} {'Sources':>30}")
    print("-" * 72)

    for city in CITIES:
        tx      = client.call_contract(AGGREGATOR_ADDRESS, "aggregate", [city, SECRETS_URL])
        receipt = client.wait_for_receipt(tx)
        data    = json.loads(receipt["result"])
        c       = data["consensus"]

        print(
            f"{data['city']:<15}"
            f"{c['temp_c']:>6.1f} C"
            f"{c['humidity_pct']:>9.0f} %"
            f"{c['wind_mps']:>7.1f} m/s"
            f"  {', '.join(data['sources_used'])}"
        )

    print("\nHistory for London:")
    history_json = client.read_contract(AGGREGATOR_ADDRESS, "get_history", ["London"])
    history = json.loads(history_json)
    for i, snap in enumerate(history[-3:], 1):          # last 3 snapshots
        c = snap["consensus"]
        print(f"  [{i}] {c['temp_c']} C  {c['description']}")


if __name__ == "__main__":
    compare_sources()
