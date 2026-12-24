"""The small part of pydantic that app/schemas/handover.py uses, so the checks run in a browser without it. No validation."""


class _Field:
    def __init__(self, default=None, default_factory=None, **_):
        self.default, self.default_factory = default, default_factory


def Field(default=None, default_factory=None, **more):
    return _Field(default, default_factory, **more)


class BaseModel:
    def __init__(self, **values):
        for cls in reversed(type(self).__mro__):
            for name in cls.__dict__.get("__annotations__", None) or getattr(cls, "__annotations__", {}) if cls not in (object, BaseModel) else ():
                default = getattr(type(self), name, None)
                if isinstance(default, _Field):
                    default = default.default_factory() if default.default_factory else default.default
                setattr(self, name, values.get(name, default))
