"""Feature contract shared by training and serving."""
import math

# `Time` is left out on purpose: in the Kaggle file it is "seconds since the first
# row of the dataset", which has no meaning for a live event.
FEATURES: list[str] = [f"V{i}" for i in range(1, 29)] + ["Amount"]
MAX_ABS_VALUE = 1e12


def validate_features(raw: dict) -> dict[str, float]:
    """Return a clean {name: float} dict or raise ValueError."""
    missing = [f for f in FEATURES if f not in raw]
    if missing:
        raise ValueError(f"missing features: {', '.join(missing)}")
    unknown = sorted(set(raw) - set(FEATURES))
    if unknown:
        raise ValueError(f"unknown features: {', '.join(unknown[:5])}")
    clean: dict[str, float] = {}
    for name in FEATURES:
        value = raw[name]
        if isinstance(value, bool):
            raise ValueError(f"{name} must be a number")
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"{name} must be a number") from None
        if not math.isfinite(number) or abs(number) > MAX_ABS_VALUE:
            raise ValueError(f"{name} is not a finite number in range")
        clean[name] = number
    if clean["Amount"] < 0:
        raise ValueError("Amount cannot be negative")
    return clean
