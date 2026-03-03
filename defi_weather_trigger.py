"""
examples/defi_weather_trigger.py
Example: trigger a parametric insurance payout when wind exceeds threshold.

Scenario
    A crop insurance smart contract automatically pays out if wind speed
    in a given city exceeds 15 m/s, verified by multi-source consensus.
"""

import os, json
from genlayer import Client

client = Client(
    rpc_url=os.getenv("GL_RPC_URL", "https://studio.genlayer.com/api"),
    private_key=os.getenv("GL_PRIVATE_KEY", ""),
)

AGGREGATOR_ADDRESS = os.getenv("AGGREGATOR_ADDRESS", "0xYourAggregatorAddress")
SECRETS_URL        = os.getenv("SECRETS_URL", "https://example.com/weather-keys")
INSURANCE_ADDRESS  = os.getenv("INSURANCE_ADDRESS", "0xYourInsuranceContract")
CITY               = "Istanbul"
WIND_THRESHOLD_MPS = 15.0


def check_and_trigger():
    print(f"Checking weather conditions for {CITY}...")

    tx = client.call_contract(AGGREGATOR_ADDRESS, "aggregate", [CITY, SECRETS_URL])
    receipt = client.wait_for_receipt(tx)
    data = json.loads(receipt["result"])

    consensus = data["consensus"]
    wind = consensus["wind_mps"]
    alerts = data.get("alerts", [])

    print(f"Wind speed : {wind} m/s  (threshold: {WIND_THRESHOLD_MPS} m/s)")
    print(f"Sources    : {', '.join(data['sources_used'])}")

    if alerts:
        print("\nAlerts triggered:")
        for a in alerts:
            print(f"  * {a}")

    if wind > WIND_THRESHOLD_MPS:
        print("\nThreshold exceeded -- triggering parametric payout...")
        payout_tx = client.call_contract(
            INSURANCE_ADDRESS,
            "trigger_payout",
            [CITY, str(wind), json.dumps(data["sources_used"])],
        )
        payout_receipt = client.wait_for_receipt(payout_tx)
        print(f"Payout tx : {payout_receipt['hash']}")
        print("Payout executed successfully.")
    else:
        print("\nNo payout required -- conditions within normal range.")


if __name__ == "__main__":
    check_and_trigger()
