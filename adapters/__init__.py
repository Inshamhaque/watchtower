from adapters.restaurant import restaurant_adapter

ADAPTERS = {
    "restaurant": restaurant_adapter,
}


def get_adapter(name: str):
    try:
        return ADAPTERS[name]
    except KeyError:
        raise ValueError(f"Unknown adapter '{name}'. Available: {sorted(ADAPTERS)}")
