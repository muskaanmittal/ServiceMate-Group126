"""Inject pre-execution failures, never ambiguous post-commit failures."""
import random
from collections import deque

class FailureSimulator:
    def __init__(self, probability=0.20, seed=None, sequences=None):
        if not 0 <= probability <= 1: raise ValueError('Invalid probability')
        self.probability = probability
        self.random = random.Random(seed)
        self.sequences = {k: deque(v) for k,v in (sequences or {}).items()}

    def fails(self, tool):
        if tool in self.sequences:
            sequence = self.sequences[tool]
            return bool(sequence.popleft()) if sequence else False
        return self.random.random() < self.probability
