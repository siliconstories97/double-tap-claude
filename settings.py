"""Read settings.toml, then your own copy in ~/.config on top of it."""
import os
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
OWN_COPY = os.path.expanduser("~/.config/double-tap-claude.toml")


def load(own_copy=OWN_COPY):
    with open(os.path.join(HERE, "settings.toml"), "rb") as f:
        settings = tomllib.load(f)
    if os.path.exists(own_copy):
        with open(own_copy, "rb") as f:
            own = tomllib.load(f)
        for section, values in own.items():
            if section not in settings or not isinstance(values, dict):
                raise ValueError(f"{own_copy}: there is no section called [{section}]")
            settings[section].update(values)
    return settings
