def scores(groups, candidates, seed):
    """Fit the upstream MLP on a bounded, weighted sample; score complete spellings."""
    try:
        import torch
        from makemore import CharDataset, ModelConfig, MLP
    except ImportError as exc:
        raise ValueError('Install torch and tensorboard for MLP ranking.') from exc
    import random
    rng = random.Random(seed)
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    choices = list(groups.values())
    sample = [rng.choice(words) for _, words in rng.choices(
        choices, weights=[weight for weight, _ in choices], k=128)]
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
    with torch.no_grad():
        logits, _ = model(x[128:])
        losses = torch.nn.functional.cross_entropy(
            logits.transpose(1, 2), y[128:], ignore_index=-1, reduction='none')
        return (-losses.sum(1) / (y[128:] >= 0).sum(1)).tolist()
