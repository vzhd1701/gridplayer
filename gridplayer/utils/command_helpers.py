class LOGIC:
    def __init__(self, *args: object) -> None:
        self.args = args


class LOGIC_UNARY:
    def __init__(self, arg: object) -> None:
        self.arg = arg


class NOT(LOGIC_UNARY): ...


class AND(LOGIC): ...


class OR(LOGIC): ...
