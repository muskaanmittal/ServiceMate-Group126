"""Independent per-tool consecutive-failure counters for one agent instance."""
class CircuitBreaker:
    def __init__(self, threshold=3):
        if threshold < 1: raise ValueError('Invalid threshold')
        self.threshold = threshold
        self.counts = {}

    def blocked(self, tool):
        return self.counts.get(tool,0) >= self.threshold

    def failure(self, tool):
        self.counts[tool] = self.counts.get(tool,0)+1

    def success(self, tool):
        self.counts[tool] = 0

    def reset(self, tool):
        self.counts.pop(tool,None)
