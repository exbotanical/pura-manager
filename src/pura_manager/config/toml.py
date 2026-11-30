from datetime import date, datetime, time

type TomlValue = (
    str
    | int
    | float
    | bool
    | datetime
    | date
    | time
    | list[TomlValue]
    | dict[str, TomlValue]
)
type TomlTable = dict[str, TomlValue]
