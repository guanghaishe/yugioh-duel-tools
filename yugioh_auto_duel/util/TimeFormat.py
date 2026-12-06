def format_elapsed(seconds: float, precision: int = 2) -> str:
    if seconds <= 60:
        return f"{seconds:.{precision}f} 秒"
    minutes, remainder = divmod(round(seconds), 60)
    return f"{minutes} 分 {remainder} 秒"
