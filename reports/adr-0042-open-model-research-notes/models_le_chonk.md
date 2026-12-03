# Mistral "Le Chonk" and open-weight base models for local RL training of a tool-calling agent

Research date: 2026-11-30. Sources: Mistral's own pages, Hugging Face model cards (read directly with the HF Hub filesystem tool), the Hugging Face release blog, and secondary press only where noted. Vendor benchmark numbers are self-reported unless stated otherwise.

## What is "Le Chonk"? (release, size, license, weights, tool calling, benchmarks)

### Takeaway
"Le Chonk" is real and is an official Mistral name. It is **Mistral Large 4 (ML4)**: about 1 trillion total parameters, a Mixture-of-Experts model with about 49B active parameters per token (52B counting embeddings and output layers), with native function calling and a 1M context. The API preview opened on 2026-10-06 and the weights came out on 2026-10-29 under a modified MIT licence (the "Mistral Ecosystem Open-Weight License"). At this size it cannot run or train on a 36 GB Mac in any useful form: even Hugging Face's 2-bit GGUF guidance assumes a 512 GB Apple Silicon Ultra machine.

### Cited Findings
- The Hugging Face model card is titled "Mistral Large 4 - Le Chonk". It describes "a 1 trillion-parameter natively multimodal Mixture-of-Experts model with 49 billion active parameters per token (52 billion including embeddings and output layers)", trained from scratch on 3,800 NVIDIA Grace Blackwell GPUs in Mistral's European datacenters. — [HF model card mistralai/Mistral-Large-4-1T-A52B](https://huggingface.co/mistralai/Mistral-Large-4-1T-A52B)
- Architecture: 128 routed experts with 4 active per token, plus 1 shared expert. It takes text and image input and has a 1M context length. — [HF model card](https://huggingface.co/mistralai/Mistral-Large-4-1T-A52B)
- Tool calling: the card lists "native function calling, JSON output, and strict JSON schema enforcement". Reasoning effort can be `low`, `medium` or `high`, with `high` as the default. — [HF model card](https://huggingface.co/mistralai/Mistral-Large-4-1T-A52B)
- The HF blog says reasoning "cannot be disabled": a request with `none` still runs at `high`. Reasoning is returned separately in `message.reasoning`. Inference Endpoints support tool calls and structured outputs. — [HF blog "Welcome Le Chonk"](https://huggingface.co/blog/mistral-large4), published 2026-10-29
- The nickname is official. Mistral's launch post is headed "Le Chonk". Press quoting the launch copy reports the line "Unofficially ML4, very officially: le Chonk." — [Mistral "Introducing Mistral Large 4"](https://mistral.ai/news/mistral-large-4/); [DataCamp](https://www.datacamp.com/blog/mistral-4-large-le-chonk) (secondary)
- Timeline: the API public preview opened on 2026-10-06 and the open weights followed on 2026-10-29. — [CNBC 2026-10-06](https://www.cnbc.com/2026/10/06/mistral-ai-model-le-chonk.html); [TechCrunch 2026-10-29](https://techcrunch.com/2026/10/29/mistral-releases-weights-for-its-trillion-parameter-ai-model-targeting-cybersecurity/); [Mistral "Le Chonk is now open weight"](https://mistral.ai/news/mistral-large-4-oss/) (the Mistral page itself carries no calendar date)
- Licence: the "Mistral Ecosystem Open-Weight License", described as "a modified version of the MIT license, for both commercial and non-commercial use — operating a Model-as-a-Service business requires a separate commercial license with Mistral." Mistral's post says use, modification, fine-tuning and commercialisation are allowed. Neither source mentions a revenue threshold. — [HF model card](https://huggingface.co/mistralai/Mistral-Large-4-1T-A52B); [Mistral OSS post](https://mistral.ai/news/mistral-large-4-oss/)
- Weights: `mistralai/Mistral-Large-4-1T-A52B` (FP8) and `mistralai/Mistral-Large-4-1T-A52B-NVFP4`. Community GGUFs are at `ggml-org/...-GGUF` and `unsloth/Mistral-Large-4-1T-A52B-GGUF`, with quants down to IQ2_XXS and Q2_K. — [HF blog](https://huggingface.co/blog/mistral-large4); [HF org listing](https://huggingface.co/mistralai)
- Hardware: "IQ2_XXS and Q2_K fit on a single Apple Silicon Ultra machine with 512 GB unified RAM". The reference FP8 serving setup uses 8× H200. The TRL LoRA example (r=16) runs on 8× B300 with FSDP and expert parallelism. — [HF blog](https://huggingface.co/blog/mistral-large4)
- Benchmarks reported by Mistral:
  - Artificial Analysis Coding Agent Index: 48%, "effectively tied" with GLM-5.3 while using 47% fewer tokens.
  - AA Intelligence Index v5: 26, the highest among Western open-weight models, though below the leading Chinese open models.
  - Terminal-Bench 4.0: 41%.
  - BrowseComp: 84.5%.
  - B3 agent-security attack resistance: 97.1%.
  — [HF model card](https://huggingface.co/mistralai/Mistral-Large-4-1T-A52B); [Mistral OSS post](https://mistral.ai/news/mistral-large-4-oss/)
- The HF blog reports different figures: DeepSWE v1.1 61.7%, Terminal-Bench 4 28.3%, Coding Agent Index 49.8%. The Terminal-Bench gap (28.3% vs 41%) probably reflects the preview versus the final checkpoint: Mistral's post says the release gained 13 points over the preview. — [HF blog](https://huggingface.co/blog/mistral-large4); [Mistral OSS post](https://mistral.ai/news/mistral-large-4-oss/)
- None of these sources reports SWE-bench Verified, BFCL or tau-bench for Le Chonk. — [Mistral OSS post](https://mistral.ai/news/mistral-large-4-oss/); [HF blog](https://huggingface.co/blog/mistral-large4)
- Independent press calls it a strong coding model that "still trails China overall" and puts it well behind Claude on coding. — [The Decoder](https://the-decoder.com/paris-based-mistral-releases-le-chonk-a-strong-coding-model-that-still-trails-china-overall/) (secondary, headline only)

### Inferences
- At 4-bit, about 1T parameters is roughly 500+ GB of weights, more than 14× the 36 GB Mac. Training at that size needs a multi-GPU Blackwell cluster. Le Chonk cannot be the local base model for ADR 0042. At most it could serve, through the Mistral API, as a judge or teacher, or as a closed-style comparison baseline.
- Because reasoning cannot be turned off, every rollout would also carry extra tokens and cost.

### Gaps
- The full text of the Mistral Ecosystem Open-Weight License was not read; only the card and blog summaries were. Before relying on it, read the LICENSE file for attribution, naming and derivative-weights clauses.
- No independent (non-vendor) SWE-bench Verified or BFCL result for ML4 was found.

## Which Mistral open models are closest and realistic (Devstral, Ministral, Mistral Small)?

### Takeaway
The realistic Mistral bases for a 36 GB Mac are **Devstral Small 2 24B** (Apache-2.0, built for agentic coding, SWE-bench Verified 68.0%) and the **Ministral 3** family (3B/8B/14B, Apache-2.0, native function calling, Base, Instruct and Reasoning checkpoints). Both lines date from December 2025 ("2512"). Mistral Small 4 is a 119B-parameter MoE with 6.5B active and is too large for 36 GB at any useful quantisation. No new small Mistral coding model appears on the Hub after Le Chonk.

### Cited Findings
- **Devstral Small 2 24B Instruct 2512**:
  - Apache-2.0, built on Mistral-Small-3.1-24B-Base, 256k context.
  - "light enough to run on a single RTX 4090 or a Mac with 32GB RAM."
  - SWE-bench Verified 68.0%, SWE-bench Multilingual 55.7%, Terminal Bench 2 22.5%. Its bigger sibling Devstral 2 (123B) scores 72.2% on SWE-bench Verified.
  - The card lists Claude Code, Cline, OpenHands and SWE-agent as supported harnesses and serves tools with vLLM `--tool-call-parser mistral --enable-auto-tool-choice`.
  - The published checkpoint is FP8.
  — [HF card](https://huggingface.co/mistralai/Devstral-Small-2-24B-Instruct-2512)
- **Ministral 3 14B Instruct 2512**:
  - Apache-2.0, 13.5B language model plus a 0.4B vision encoder, 256k context.
  - "best-in-class agentic capabilities with native function calling and JSON outputting".
  - "fitting in 24GB of VRAM in FP8, and less if further quantized".
  - The family includes Base (BF16), Instruct (FP8) and Reasoning (BF16) checkpoints at 3B, 8B and 14B. The card lists "Fine-tuning and specialization" as a use case.
  - The card's agentic results are reasoning and chat benchmarks only (AIME, GPQA, LiveCodeBench 0.646 for 14B). It gives no SWE-bench or BFCL numbers.
  — [HF card](https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512)
- **Mistral Small 4 119B A6B (2603)**: Apache-2.0, MoE with 128 experts (4 active), 119B total and 6.5B active, 256k context. It merges the Instruct, Reasoning (formerly Magistral) and Devstral lines into one model with function calling. — [HF card](https://huggingface.co/mistralai/Mistral-Small-4-119B-2603)
- The mistralai Hub organisation, sorted by date, shows only these releases after March 2026: Mistral-Large-4 (2026-10), Leanstral-1.5-119B-A6B, Shieldstral-1.0-3B, Timestral time-series models, Voxtral speech models and Mistral-Medium-3.5-128B. None is a new small coding or tool-calling model. — [HF Hub listing, mistralai](https://huggingface.co/mistralai)

### Inferences
- Devstral Small 2 24B is a 24B dense model. Weights are about 48 GB in bf16, about 24 GB in 8-bit and about 13–14 GB in 4-bit (bytes-per-parameter arithmetic, not a measured value). 4-bit inference fits in 36 GB, and so does 4-bit QLoRA SFT. GRPO is tight because it needs several rollouts per prompt plus the KV cache.
- Ministral 3 8B or 14B (Base or Instruct) is the most comfortable Mistral option for local GRPO with QLoRA. It is Apache-2.0, has native function calling, and comes with a Base checkpoint for clean RL.
- Mistral Small 4 is about 60 GB at 4-bit and does not fit (arithmetic inference).

### Gaps
- No BFCL or tau-bench score was found for Devstral Small 2 or Ministral 3 in their cards.
- These cards do not say whether MLX tooling (mlx-lm, mlx-lm-lora) supports the Ministral 3 or Devstral 2 architecture changes (Llama-4-style rope scaling, scalable softmax).

## Other strong open tool-calling bases in the 3B–32B range

### Takeaway
As of November 2026 the strongest small open agentic bases on the Hub are **Qwen3.8-27B** (Apache-2.0, dense, vendor-reported SWE-bench Pro 61.7 and Terminal-Bench 2.1 73.0), **Qwen3.6-35B-A3B / Qwen3.5-35B-A3B** (MoE with about 3B active), **Qwen3.5-9B** (the exact model behind Agent Lightning's 41.8→56.4 SWE-bench Verified result), **Gemma 4** (Apache-2.0 per its card; 31B dense or 26B-A4B MoE; tau2 76.9% for 31B) and **gpt-oss-20b** (Apache-2.0, 21B MoE with 3.6B active, fits in about 16 GB). For reproducing the Agent Lightning recipe, Qwen3.5-9B is the closest match.

### Cited Findings
- **Qwen3.8-27B**:
  - Apache-2.0, dense 27B vision-language model, 64 layers of hybrid Gated DeltaNet and Gated Attention.
  - 262k native context, extensible to 1M. Thinking mode can be switched on or off, with `reasoning_effort`.
  - The card's citation gives August 2026; the repo was last updated 2026-11-07.
  - Vendor numbers (Qwen3.8-27B / Qwen3.6-27B): Terminal Bench 2.1 73.0 / 63.4; SWE-bench Pro 61.7 / 53.5; DeepSWE 1.1 42.2 / 13.3; IFBench 79.5 / 69.1; ClawEval-MM tool use 57.4 / 42.6 (Pass@3).
  - The card does not report SWE-bench Verified, BFCL or tau-bench, and it names no tool-call parser.
  — [HF card](https://huggingface.co/Qwen/Qwen3.8-27B)
- **Qwen3.8-Flash-Next**: 125B total with 6B active, plus 51B of n-gram embeddings. It ships under a non-Apache "qwen-community-1.0" licence and is described as an experimental preview of the Qwen4 architecture. It is too large for 36 GB, and its licence is more restrictive. — [HF card](https://huggingface.co/Qwen/Qwen3.8-Flash-Next)
- **Qwen3.8 sizes**: the Hub shows only 27B, Flash-Next and 2.4T-A95B. No Qwen3.8 model below 27B exists. The small sizes are still in Qwen3.5 (0.8B, 2B, 4B and 9B, each with Base and post-trained versions) and in Qwen3.6 (27B and 35B-A3B). — [HF Hub listing, Qwen](https://huggingface.co/Qwen)
- **Agent Lightning v1.0** raised **Qwen3.5-9B** from 41.8% to 56.4% on SWE-bench Verified (Pass@1). It used about 6,000 SWE-smith training examples inside the mini-SWE-agent harness. The trained checkpoint was not published. One analysis warns that the score belongs to the whole stack (model, harness, data selection and configuration), not to the base model. — [Neurohive](https://neurohive.io/en/state-of-the-art/agent-lightning-v1-0/); [quasa.io](https://quasa.io/insights/agent-lightning-gains-14-6-swe-bench-points-inside-a-real-harness); [alphaXiv 2608.17528](https://www.alphaxiv.org/abs/2608.17528) (secondary summaries; primary repo not opened in this pass)
- **Gemma 4**:
  - The card metadata says "apache-2.0". The licence link points to a Gemma 4 licence document, which should be checked.
  - Sizes: E2B, E4B, 12B, 26B-A4B (MoE) and 31B (dense). Context is 256K for 12B and up, 128K for E2B and E4B.
  - "Native support for structured tool use".
  - Tau2 (average over 3): 31B 76.9%, 26B-A4B 68.2%, 12B 69.0%, E4B 42.2%, against Gemma 3 27B at 16.2%. LiveCodeBench v6: 31B 80.0%.
  - The technical report (arXiv 2607.02770) was published 2026-07-02.
  - The card reports no SWE-bench or BFCL.
  — [HF card google/gemma-4-31B-it](https://huggingface.co/google/gemma-4-31B-it)
- **gpt-oss-20b**:
  - Apache-2.0, 21B parameters with 3.6B active.
  - MoE weights were post-trained in MXFP4, so the model runs "within 16GB of memory".
  - Native function calling and structured outputs. It must use the harmony response format "as it will not work correctly otherwise".
  - The card states it is fine-tunable. It was released in August 2025, so it is older than the other candidates.
  — [HF card openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b)
- **Comparison baselines** from the Devstral Small 2 card (self-reported or public figures): SWE-bench Verified Qwen 3 Coder Plus 69.6%, GLM 4.6 68.0%, Claude Sonnet 4.5 77.2%. All of these are large or closed models, shown only as reference points. — [HF card Devstral Small 2](https://huggingface.co/mistralai/Devstral-Small-2-24B-Instruct-2512)

### Inferences
- For Agent Braid's problem (does the agent call `analyze-work` without being told, and is the request valid), the skill to train is tool-selection policy, not SWE-bench-level coding. A small model with native function calling (Ministral 3 8B, Qwen3.5-9B, Gemma 4 12B, gpt-oss-20b) is a sufficient base. Choosing for raw SWE-bench strength matters less than choosing for chat-template and tool-format compatibility with the MCP harness.
- The training model would replace Claude Code's model inside the harness, so any result transfers only to the open-model agent, not to Claude. That caveat matters when interpreting the 53/300 baseline.

### Gaps
- I did not find an up-to-date (November 2026) BFCL v4 leaderboard snapshot covering Qwen3.8, Gemma 4, Ministral 3 and Devstral Small 2 under one methodology. The leaderboard was not fetched in this pass.
- I found no independent SWE-bench Verified numbers for Qwen3.8-27B or Gemma 4.
- The GLM and DeepSeek small distills were not checked in this pass.

## Memory: what fits in 36 GB unified memory on an M3 Pro (inference vs LoRA/QLoRA vs full fine-tuning)

### Takeaway
On a 36 GB M3 Pro the split is roughly this. 4-bit inference fits models up to about 27–35B. QLoRA SFT fits up to about 24–27B with batch size 1 and gradient checkpointing. GRPO-style RL, which needs several sampled rollouts per prompt, is realistic only at about 3–14B under 4-bit QLoRA. Full fine-tuning is out of reach above roughly 1–3B. Only the tooling guidance below is sourced; the size thresholds are arithmetic inferences, not measurements on this machine.

### Cited Findings
- The mlx-lm-lora tool supports SFT, DPO, GRPO, GSPO, Dr. GRPO, DAPO, PPO and others. It does QLoRA on 4-bit, 6-bit or 8-bit quantised bases (`--load-in-4bits` and so on).
- Its memory guidance: 7B with `--batch-size 2 --num-layers 8 --load-in-8bits`; 13B and above with `--batch-size 1 --num-layers 4 --load-in-4bits --grad-checkpoint`.
- Its benchmarks were run on an M4 Pro with 24 GB:
  - Qwen3-0.6B SFT: about 2 GB.
  - Qwen3-0.6B GRPO: about 9–20 GB.
  - Qwen3-8B 4-bit SFT: about 6–10 GB.
- The README does not describe tool-calling or multi-turn agentic RL support.
— [GitHub Goekdeniz-Guelmez/mlx-lm-lora](https://github.com/Goekdeniz-Guelmez/mlx-lm-lora)
- The tool auto-detects hybrid recurrent architectures, including "Qwen3.5/Next", for memory handling. The README does not list Gemma 4, Ministral 3 or gpt-oss. — [GitHub mlx-lm-lora](https://github.com/Goekdeniz-Guelmez/mlx-lm-lora)
- Vendor size statements:
  - Devstral Small 2 24B runs on a "Mac with 32GB RAM". — [HF card](https://huggingface.co/mistralai/Devstral-Small-2-24B-Instruct-2512)
  - Ministral 3 14B fits in "24GB of VRAM in FP8". — [HF card](https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512)
  - gpt-oss-20b runs "within 16GB". — [HF card](https://huggingface.co/openai/gpt-oss-20b)
  - Le Chonk at 2-bit needs a 512 GB Mac. — [HF blog](https://huggingface.co/blog/mistral-large4)
- Search found no source that quantifies GRPO memory for 14B or 24B models on a 36 GB Mac. — [web search, MLX LoRA guides](https://github.com/Goekdeniz-Guelmez/mlx-lm-lora)

### Inferences
- Weight-size arithmetic (about 2, 1 and 0.55 bytes per parameter for bf16, 8-bit and 4-bit, excluding KV cache and activations):

| Model | bf16 weights | 8-bit | 4-bit | Inference 36 GB | QLoRA SFT 36 GB | Local GRPO 36 GB |
|---|---|---|---|---|---|---|
| Ministral 3 3B | ~7 GB | ~3.5 GB | ~2 GB | yes | yes | yes |
| Ministral 3 8B / Qwen3.5-9B | ~16–18 GB | ~8–9 GB | ~5 GB | yes | yes | likely yes (4-bit, small group) |
| Gemma 4 12B / Ministral 3 14B | ~24–28 GB | ~12–14 GB | ~7–8 GB | yes | yes | tight; short rollouts only |
| gpt-oss-20b (MXFP4 native) | ~13–16 GB as shipped | — | — | yes | plausible (LoRA on MoE; tooling unverified) | uncertain |
| Devstral Small 2 24B | ~48 GB | ~24 GB | ~13–14 GB | yes (4-bit) | marginal | probably no |
| Qwen3.8-27B / Qwen3.6-27B | ~54 GB | ~27 GB | ~15 GB | yes (4-bit) | marginal | probably no |
| Qwen3.6-35B-A3B (MoE) | ~70 GB | ~35 GB | ~19–20 GB | yes (4-bit) | marginal | probably no |
| Mistral Small 4 119B-A6B | ~238 GB | ~119 GB | ~60+ GB | no | no | no |
| Mistral Large 4 "Le Chonk" | ~2 TB | ~1 TB (FP8 ship) | ~500+ GB | no | no | no |

- Full fine-tuning with AdamW in mixed precision needs about 16 bytes per parameter (weights, gradients and optimizer states). A 9B model would need about 144 GB, so full fine-tuning is excluded above roughly 1–2B on this machine.
- macOS reserves part of unified memory for the system, and the default GPU wired limit is below the full 36 GB. The usable budget is probably about 26–30 GB. This is unverified and was not sourced in this pass.
- GRPO generates G completions per prompt, so tool-calling rollouts need room for G sequences with tool outputs in context. A 9B model at 4-bit with G=4–8 and short contexts is the plausible upper end for local RL. Anything larger should rent a single cloud GPU (24–80 GB).

### Gaps
- There is no measured GRPO memory or throughput for any candidate on an M3 Pro with 36 GB. A short local benchmark would settle it.
- The macOS GPU wired-memory limit for 36 GB machines was not verified from a primary source.
- Whether Agent Lightning's trainer (typically vLLM and verl on CUDA) runs on Apple Silicon at all was not checked. It likely does not, and if so the local path would need MLX-native tooling (mlx-lm-lora GRPO) instead.

## Licensing constraints for training and redistributing fine-tuned weights

### Takeaway
Apache-2.0 bases (Devstral Small 2, Ministral 3, Mistral Small 4, Qwen3.5/3.6/3.8-27B, gpt-oss-20b, and Gemma 4 per its card metadata) allow fine-tuning and redistributing derived weights commercially, subject to notice and attribution. Le Chonk's modified-MIT licence also allows fine-tuning and commercial use but requires a separate commercial licence to run a Model-as-a-Service business. Qwen3.8-Flash-Next uses a separate "qwen-community-1.0" licence that needs its own review.

### Cited Findings
- Devstral Small 2: "Apache 2.0 License: Open-source license allowing usage and modification for both commercial and non-commercial purposes." — [HF card](https://huggingface.co/mistralai/Devstral-Small-2-24B-Instruct-2512)
- Ministral 3 14B: Apache-2.0, same wording. — [HF card](https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512)
- Mistral Small 4: Apache-2.0. — [HF card](https://huggingface.co/mistralai/Mistral-Small-4-119B-2603)
- Mistral Large 4: a modified MIT licence for commercial and non-commercial use; "operating a Model-as-a-Service business requires a separate commercial license with Mistral." — [HF card](https://huggingface.co/mistralai/Mistral-Large-4-1T-A52B); [Mistral OSS post](https://mistral.ai/news/mistral-large-4-oss/)
- Qwen3.8-27B: Apache-2.0. Qwen3.8-Flash-Next: `license: other`, `license_name: qwen-community-1.0`. — [HF Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B); [HF Qwen3.8-Flash-Next](https://huggingface.co/Qwen/Qwen3.8-Flash-Next)
- gpt-oss-20b: "Permissive Apache 2.0 license: Build freely without copyleft restrictions or patent risk". — [HF card](https://huggingface.co/openai/gpt-oss-20b)
- Gemma 4: card metadata "apache-2.0", with a licence link to a Gemma 4 licence document. — [HF card](https://huggingface.co/google/gemma-4-31B-it)

### Inferences
- For a project that may publish trained adapters or weights alongside an open-source plugin, the lowest-friction bases are Apache-2.0 ones: Ministral 3, Devstral Small 2, Qwen3.5/3.6/3.8 dense and gpt-oss-20b.
- If the trained model stays private and local, only for research evidence, the licence differences hardly matter at this size. They would matter only for Le Chonk's MaaS clause if served as a hosted service.

### Gaps
- None of the full LICENSE texts were read (Gemma 4 licence document, Mistral Ecosystem Open-Weight License, qwen-community-1.0). It is not verified whether Gemma 4's licence adds use-policy restrictions beyond Apache-2.0, as earlier Gemma terms did.
- The data licences for training corpora (for example SWE-smith) were not reviewed.
