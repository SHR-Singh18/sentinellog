"""Small multinomial Naive Bayes baseline. Scores are uncalibrated."""
import csv
import math
import re
from collections import Counter, defaultdict
from pathlib import Path


def words(text):
    return re.findall(r"[a-z]{3,}", text.lower())


class Router:
    def __init__(self, path=Path(__file__).with_name('examples.csv')):
        self.counts = defaultdict(Counter)
        self.priors = Counter()
        with path.open(encoding="utf8") as f:
            for row in csv.DictReader(f):
                self.priors[row["queue"]] += 1
                self.counts[row["queue"]].update(words(row["text"]))
        self.vocabulary = set().union(*self.counts.values())
        self.sizes = {k: v.total() + len(self.vocabulary) for k, v in self.counts.items()}

    def predict(self, text):
        tokens = [t for t in words(text) if t in self.vocabulary]
        if len(set(tokens)) < 2:
            return "Review"
        scores = {}
        for name, counts in self.counts.items():
            score = math.log(self.priors[name] / self.priors.total())
            for token in tokens:
                score += math.log((counts[token] + 1) / self.sizes[name])
            scores[name] = score
        first, second = sorted(scores, key=scores.get, reverse=True)[:2]
        return first if scores[first] - scores[second] >= math.log(2) else "Review"
