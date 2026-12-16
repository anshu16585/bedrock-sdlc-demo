"""Tiny demo service: price an order. Deployed as a Lambda with no public URL."""
import json

DISCOUNTS = {"WELCOME10": 10, "VIP20": 20, "SPRING15": 15}


def quote(items, code=None):
    if not items:
        raise ValueError("items must not be empty")
    subtotal = 0
    for item in items:
        if item["qty"] < 1 or item["price_cents"] < 0:
            raise ValueError("qty must be >= 1 and price_cents >= 0")
        subtotal += item["qty"] * item["price_cents"]
    percent = DISCOUNTS.get(code, 0)
    return {"subtotal_cents": subtotal, "total_cents": subtotal - subtotal * percent // 100}


def lambda_handler(event, context):
    try:
        return {"statusCode": 200, "body": json.dumps(quote(event.get("items"), event.get("code")))}
    except (ValueError, KeyError, TypeError) as err:
        return {"statusCode": 400, "body": json.dumps({"error": str(err)})}
