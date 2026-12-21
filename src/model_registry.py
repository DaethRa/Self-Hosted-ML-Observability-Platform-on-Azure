import argparse
import os

import mlflow
from mlflow.tracking import MlflowClient

MODEL_NAME = "olist_model"

mlflow.set_tracking_uri(
    os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
)

client = MlflowClient()


def get_aliases():
    return client.get_registered_model(MODEL_NAME).aliases


def status():
    print("Model:", MODEL_NAME)

    for alias, version in get_aliases().items():
        print(f"{alias}: Version {version}")


def validate_version(version):
    model = client.get_model_version(MODEL_NAME, version)

    if model.status != "READY":
        raise RuntimeError(f"Version {version} is not READY")


def select_challenger(version):
    validate_version(version)

    if version == get_aliases().get("champion"):
        raise RuntimeError("Version is already champion")

    client.set_registered_model_alias(
        MODEL_NAME, "challenger", version
    )

    print(f"Challenger selected: Version {version}")


def promote():
    aliases = get_aliases()

    champion = aliases["champion"]
    challenger = aliases["challenger"]

    if champion == challenger:
        raise RuntimeError("Champion and challenger are identical")

    validate_version(challenger)

    # Save the previous production version
    client.set_registered_model_alias(
        MODEL_NAME, "previous_champion", champion
    )

    # Promote challenger
    client.set_registered_model_alias(
        MODEL_NAME, "champion", challenger
    )

    # Keep the old model as a candidate
    client.set_registered_model_alias(
        MODEL_NAME, "challenger", champion
    )

    print(f"Promotion: Version {champion} -> Version {challenger}")


def rollback():
    aliases = get_aliases()

    champion = aliases["champion"]
    previous = aliases["previous_champion"]

    if champion == previous:
        print("Already rolled back")
        return

    validate_version(previous)

    client.set_registered_model_alias(
        MODEL_NAME, "champion", previous
    )

    client.set_registered_model_alias(
        MODEL_NAME, "challenger", champion
    )

    print(f"Rollback: Version {champion} -> Version {previous}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    commands = parser.add_subparsers(
        dest="command", required=True
    )

    commands.add_parser("status")
    commands.add_parser("promote")
    commands.add_parser("rollback")

    select = commands.add_parser("select")
    select.add_argument("version", type=str)

    args = parser.parse_args()

    if args.command == "status":
        status()
    elif args.command == "select":
        select_challenger(args.version)
    elif args.command == "promote":
        promote()
    elif args.command == "rollback":
        rollback()