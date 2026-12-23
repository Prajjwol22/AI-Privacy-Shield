"""Exercise the default installation without opening a port or displaying a key."""

from .bridge import scan
from .engine import model_for_mode, restore_text


def main():
    sample = "Name: Taylor Young\nPassword: dummy-test-only"
    result = scan(sample, model_for_mode("Fast"), True)
    restored = restore_text(result["preview"], result["mapping"])
    if (
        "dummy-test-only" in str(result)
        or "dummy-test-only" in restored
        or "Taylor Young" in result["preview"]
        or "Taylor Young" not in restored
    ):
        raise SystemExit("Local self-check failed.")
    print("Fast mode ready. The synthetic masking and restoration check passed.")


if __name__ == "__main__":
    main()
