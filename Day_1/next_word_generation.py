import numpy as np
vocab = ["the", "cat", "sat", "on", "mat", "."]
def softmax(logits):
    # Subtract the max before exponentiating so exp() can't overflow.
    # The result is mathematically identical.
    z = logits - np.max(logits)
    e = np.exp(z)
    return e / e.sum()
# Scores for the next token, given the last token (order: the, cat, sat, on, mat, .)
toy_scores = {
    "the": [-2.0,  2.0, -2.0, -2.0,  1.8, -2.0],  # "the" -> cat or mat
    "cat": [-2.0, -2.0,  2.5, -2.0, -2.0,  0.5],  # "cat" -> sat (sometimes ".")
    "sat": [-2.0, -2.0, -2.0,  3.0, -2.0, -2.0],  # "sat" -> on
    "on":  [ 3.0, -2.0, -2.0, -2.0, -2.0, -2.0],  # "on"  -> the
    "mat": [-2.0, -2.0,  0.5, -2.0, -2.0,  2.0],  # "mat" -> "." (sometimes sat)
}

def generate(prompt, rng, max_tokens=12):
    tokens = prompt.split()
    for _ in range(max_tokens):               # a length cap, so it can't run forever
        p = softmax(np.array(toy_scores[tokens[-1]]))
        nxt = str(rng.choice(vocab, p=p))     # sample, don't take the top
        tokens.append(nxt)                    # append the output to the input...
        if nxt == ".":                        # ...and stop at a stop token
            break
    return " ".join(tokens)

for seed in range(5):
    print(f"run {seed+1}:", generate("the", np.random.default_rng(seed)))