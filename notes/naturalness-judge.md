# Grading "does it sound Estonian" — model research

Researched 27 Nov 2026. The goal is to find Estonian lines that are correct word for word, maybe even grammatical, but sound like translationese. "Judge style classifier" here means an LLM-as-a-judge. The closest named method is **G-Eval** ([Liu et al., 2023](https://arxiv.org/abs/2303.16634)): the model fills in a scoring form, and the score is the probability-weighted average Σ p(sᵢ)·sᵢ over the score tokens, not the single digit it prints.

## Candidate models

"Fits in 12 GB" is an estimate from GGUF file sizes (weights plus a short context), not something the model cards state.

| Model | Org | Base / size | Licence | Instruct? | Fits 12 GB? | Estonian quality evidence |
|---|---|---|---|---|---|---|
| [Llama-3.1-EstLLM-8B-Instruct-1125](https://huggingface.co/tartuNLP/Llama-3.1-EstLLM-8B-Instruct-1125) | TartuNLP + TalTechNLP | Llama-3.1-8B, ~35B tokens continued pretraining, SFT + DPO | Llama 3.1 | Yes | Yes: [GGUF](https://huggingface.co/mradermacher/Llama-3.1-EstLLM-8B-Instruct-1125-GGUF) Q8_0 8.54 GB, Q6_K 6.6 GB, Q4_K_M 4.92 GB | Grammar-et 0.831 (Llama-3.1-8B-Instruct 0.657, Gemma-3-12B 0.789, EuroLLM-9B 0.644); arena Elo above EuroLLM-9B ([paper](https://arxiv.org/abs/2603.02041)). 4096-token context; labelled a prototype |
| [Llama-3.1-EstLLM-8B-0525](https://huggingface.co/tartuNLP/Llama-3.1-EstLLM-8B-0525) (base) | same | Llama-3.1-8B | Llama 3.1 | No | Yes ([GGUF](https://huggingface.co/mradermacher/Llama-3.1-EstLLM-8B-0525-GGUF)) | Estonian average 69.5 vs 54.0 for Llama-3.1-8B; grammar 87.5 vs 65.8. Best choice for log-prob scoring |
| [Apertus-EstLLM-8B-Instruct-0326](https://huggingface.co/tartuNLP/Apertus-EstLLM-8B-Instruct-0326) | same | Apertus-8B | Apache-2.0 | Yes | Yes ([GGUF](https://huggingface.co/mradermacher/Apertus-EstLLM-8B-Instruct-0326-GGUF)) | Weaker: Grammar-et 0.713. Only if the Llama licence matters |
| [Llama-3.1-EstLLM-70B-Instruct-0826](https://huggingface.co/tartuNLP/Llama-3.1-EstLLM-70B-Instruct-0826) | same | Llama-3.1-70B | Llama 3.1 | Yes | No | Best Estonian scores (Grammar-et 0.895). Rented GPU only |
| [Llama-3.1-EstLLM-70B-Reward-TehisaruBaromeeter](https://huggingface.co/tartuNLP/Llama-3.1-EstLLM-70B-Reward-TehisaruBaromeeter) | TartuNLP | 70B reward model | Llama 3.1 | Scalar reward | No | Trained on Estonian arena votes; could rank alternatives, not built for naturalness |
| [Llammas-base-p1-llama-errors-p2-GEC](https://huggingface.co/tartuNLP/Llammas-base-p1-llama-errors-p2-GEC) | TartuNLP | Llammas-base 7B, GEC fine-tune | Llama 2 | Single task | Yes | F0.5 69.97 on EstGEC-L2 vs GPT-4-turbo 67.67 ([paper](https://arxiv.org/abs/2403.05493)) |
| [EuroLLM-9B-Instruct-2512](https://huggingface.co/utter-project/EuroLLM-9B-Instruct-2512) | UTTER | 9B | Apache-2.0 | Yes | Yes | Grammar-et 0.644; weaker than EstLLM |

Older [Llammas](https://huggingface.co/tartuNLP/Llammas) says on its own card that it is no longer the best open model.

## Recommended approach

1. **Log-prob (SLOR) with the base EstLLM-8B-0525 at Q8_0.** Mean token log-probability of the line minus a unigram baseline, with a fixed Estonian game-dialogue context before it, scoring only the line's own tokens. Works best comparatively: rank the 2–5 candidate translations of the same row.
2. **G-Eval judge with EstLLM-8B-Instruct-1125 at Q6_K/Q8_0.** Estonian prompt: rate naturalness 1–5, where 1 = calque/translationese. Give it the English source and 3–4 rated examples, force a single-digit answer, and take the expected value from the top logprobs. Ask for a reason only for flagged lines, in a second pass.
3. **Calibrate both** on 200–300 native-rated lines from the mod itself, with some deliberate calques mixed in. Check Spearman correlation and ROC-AUC per signal and for their mix. Set thresholds for high recall of bad lines, since flagged lines go to a person anyway. Normalise within each string group.

Secondary options: a GEC model's rewrite + edit distance catches grammar and case errors but mostly leaves grammatical calques alone, so it is a pre-filter only. A trained classifier (EstBERT/EstRoBERTa, original Estonian vs machine-translated Estonian) is worth building only if 1 and 2 fall short.

## Caveats

- No model above has been evaluated on naturalness or translationese, and no Estonian translationese dataset was found. The TalTech [grammar_et](https://huggingface.co/datasets/TalTechNLP/grammar_et) set and [EstGEC](https://github.com/TartuNLP/estgec) are grammar data, not naturalness data.
- Perplexity can favour literal MT-style text over fluent human phrasing, which is why the score is calibrated and used comparatively.
- Some of EstLLM's fine-tuning data was machine-translated, so the judge may itself tolerate translationese (inference, untested).
- Item names and UI labels are too short for reliable scores.
- Unverified: tartuNLP's `Llama-3.1-8B-est-{gec,ged,gee}-july-2025` models have empty cards; the `ged` one may be an error detector worth checking.

## Background on translationese detection

- Fine-tuned BERT classifiers separate original from translated text at 85–94% accuracy (DE/EN/ES; [Pylypenko et al. 2021](https://arxiv.org/abs/2109.07604)).
- Perplexity under Llama-3.1-8B correlates with human-marked translationese spans ([Li et al. 2025](https://arxiv.org/abs/2503.04369)).
- SLOR correlates better with human fluency judgements than raw LM scores ([Kann et al. 2018](https://aclanthology.org/K18-1031/)).
