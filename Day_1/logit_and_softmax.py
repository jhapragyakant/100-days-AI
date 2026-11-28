import numpy as np

vocab = ["the", "cat", "sat", "on", "mat", "."]

def softmax(logits):
    # Subtract the max before exponentiating so exp() can't overflow.
    # The result is mathematically identical.
    z = logits - np.max(logits)
    e = np.exp(z)
    return e / e.sum()

# Pretend the model read "the cat sat on the" and produced these scores
logits = np.array([-1.0, 1.5, 0.0, -1.0, 3.0, 0.5])
probs = softmax(logits)

for tok, p in sorted(zip(vocab, probs), key=lambda x: -x[1]):
    print(f"{tok:>4}: {p:.3f}")

print("greedy pick:", vocab[int(np.argmax(probs))])

# Sampling: draw tokens in proportion to their probability
rng = np.random.default_rng(42)          # fixed seed so your output matches mine
print("10 samples :", [str(t) for t in rng.choice(vocab, size=10, p=probs)])