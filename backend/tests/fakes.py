class FakeScoringClient:
    def __init__(self, replies: list[str]):
        self._replies = list(replies)
        self.calls = 0
        self.requests: list[str] = []

    def complete(self, request: str) -> str:
        self.calls += 1
        self.requests.append(request)
        if not self._replies:
            raise AssertionError("FakeScoringClient has no reply left")
        return self._replies.pop(0)
