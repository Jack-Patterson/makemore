import math
import random
from collections import Counter
from functools import lru_cache


def controls(data):
    mode = data.get('neural', '')
    temperature = data.get('temperature', 1)
    top = data.get('topK', 0)
    if mode not in ('', 'yes', 'sample'):
        raise ValueError('Unknown generation mode.')
    if type(temperature) not in (float, int) or not 0.2 <= temperature <= 2:
        raise ValueError('Temperature must be between 0.2 and 2.')
    if type(top) is not int or not 0 <= top <= 128:
        raise ValueError('Top K must be a whole number from 0 to 128.')
    return mode, temperature, top


def train(groups, candidates, seed):
    """Fit the upstream MLP on a bounded, weighted sample."""
    try:
        import torch
        from makemore import CharDataset, ModelConfig, MLP
    except ImportError as exc:
        raise ValueError('Install torch and tensorboard for MLP modes.') from exc
    rng = random.Random(seed)
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    names = rng.choices(list(groups), weights=[w for w, _ in groups.values()], k=128)
    sample = [rng.choice(groups[name][1]) for name in names]
    vocab = sorted(set(''.join(sample + candidates)))
    dataset = CharDataset(sample + candidates, vocab, 40)
    x, y = map(torch.stack, zip(*(dataset[i] for i in range(len(dataset)))))
    model = MLP(ModelConfig(block_size=3, vocab_size=len(vocab)+1, n_embd=12, n_embd2=32))
    opt = torch.optim.AdamW(model.parameters(), lr=0.025)
    for _ in range(60):
        ix = torch.randint(128, (24,))
        _, loss = model(x[ix], y[ix])
        opt.zero_grad()
        loss.backward()
        opt.step()
    return torch, model.eval(), dataset, x, y, Counter(names)


def scores(groups, candidates, seed):
    torch, model, _, x, y, _ = train(groups, candidates, seed)
    with torch.no_grad():
        logits, _ = model(x[128:])
        losses = torch.nn.functional.cross_entropy(
            logits.transpose(1, 2), y[128:], ignore_index=-1, reduction='none')
        return (-losses.sum(1) / (y[128:] >= 0).sum(1)).tolist()


def sampler(groups, seed, temperature, top):
    torch, model, dataset, _, _, counts = train(groups, [], seed)

    @lru_cache(maxsize=1024)
    def logits(context):
        # Same start token as CharDataset. Unseen fixed letters use MLP's blank.
        tokens = [0] + [dataset.stoi.get(c, model.vocab_size) for c in context]
        with torch.no_grad():
            values, _ = model(torch.tensor([tokens[-model.block_size:]]))
        return values[0, -1].tolist()

    def draw(word, allowed, rng):
        values = logits(word[-model.block_size:])
        options = [(c, values[i]) for c, i in dataset.stoi.items() if allowed(c)]
        if not options:
            return ''
        options.sort(key=lambda pair: -pair[1])
        best = options[0][1]
        kept = options[:top or None]
        weights = [math.exp((v - best) / temperature) for _, v in kept]
        return rng.choices(kept, weights=weights)[0][0]

    return draw, counts
