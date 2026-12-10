# Mac-only feasibility: GRPO + LoRA on an M3 Pro (36 GB) and Agent Lightning v1.x requirements

State as of 2026-11-30. "Measured" means a number someone reported from a real run. "Estimate" means my own arithmetic from measured inputs, with the assumptions shown. No benchmarks were run for these notes.

## 1. MLX ecosystem: LoRA/QLoRA and GRPO on Apple Silicon

### Takeaway
MLX has working LoRA/QLoRA and several community GRPO implementations. The most complete is `mlx-lm-lora`, which offers GRPO, Dr. GRPO, DAPO, GSPO and custom reward files. All of them are built for single-turn prompt to completion with a reward function. None supports multi-turn tool-calling episodes against an external environment such as an MCP server. The one GRPO speed figure published for MLX is slow: about 0.02 it/s for a 0.6B model on an M4 Pro.

### Cited Findings
- `mlx-lm-lora` trains LLMs locally on Apple Silicon with MLX and is installed with pip. Its GRPO mode generates several responses per prompt and learns from their relative quality. It is run with `--train-mode grpo`, and older releases (0.1.4) used `mlx_lm.lora --fine-tune-type grpo`, so the flags differ between versions — [PyPI mlx-lm-lora](https://pypi.org/project/mlx-lm-lora/); [PyPI 0.1.4](https://pypi.org/project/mlx-lm-lora/0.1.4/)
- Training modes listed: SFT, DPO, DSLA, CPO, ORPO, GRPO, GSPO, Dr. GRPO, DAPO, Online DPO, XPO, RLHF Reinforce, PPO, KLPO. Training types: LoRA, DoRA, full precision. "QLoRA with 4-bit, 6-bit, or 8-bit quantization" via `--load-in-4bits/6bits/8bits` — [GitHub mlx-lm-lora](https://github.com/Goekdeniz-Guelmez/mlx-lm-lora)
- GRPO flags: `--group-size` (default 4), `--max-completion-length` (default 512), `--temperature` (default 0.8), `--epsilon` (default 1e-4), `--reward-functions`, `--reward-functions-file` (custom Python rewards that receive `prompts`, `completions`, `answer`, `types` in batches), `--reward-weights`, `--grpo-loss-type` (`grpo`/`bnpo`/`dr_grpo`). The README does not mention multi-turn, tool use or external environments for GRPO — [mlx-lm-lora README](https://raw.githubusercontent.com/Goekdeniz-Guelmez/mlx-lm-lora/main/README.md)
- Measured, by the project itself and labelled approximate: GRPO on Qwen3-0.6B ran at about 0.02 it/s using about 9–20 GB on an M4 Pro with 24 GB, against about 0.04 it/s using 76–80 GB VRAM with Unsloth on an A100 80 GB. mlx-tune ran out of memory. Settings were batch size 1, max context 4096 and 100 training steps. The README does not define "iteration" (it is probably one training step) or state the group size used (the default is 4) — [mlx-lm-lora README](https://raw.githubusercontent.com/Goekdeniz-Guelmez/mlx-lm-lora/main/README.md)
- Measured, same source: SFT on Qwen3-8B at 4-bit ran at about 4.1 it/s using 6–10 GB on the M4 Pro 24 GB, against about 1.3 it/s on an A100 — [GitHub mlx-lm-lora](https://github.com/Goekdeniz-Guelmez/mlx-lm-lora)
- Other MLX GRPO projects: `mlx-guided-grpo`, a GRPO framework with curriculum learning whose README suggests a quantized Qwen2.5-3B and a smaller group size when training is slow; `mlxsmith`, a passthrough to mlx-lm-lora's GRPO variants; and MLX LoRA Studio, a GUI over mlx-lm-lora — [mlx-guided-grpo](https://awesome.ecosyste.ms/projects/github.com%2Fadeelahmad%2Fmlx-guided-grpo); [mlxsmith](https://github.com/hmbown/mlxsmith); [MLX LoRA Studio](https://goekdeniz-guelmez.github.io/MLX-LoRA-Studio/)
- `mlx-tune` (renamed from `unsloth-mlx`) is a community project with an Unsloth-style API, not an official Unsloth project. It requires macOS 13+ and 16 GB+ of unified memory, or 32 GB+ for 7B+ models — [mlx-tune / unsloth-mlx search summary](https://github.com/luongnv89/unsloth-mlx); [PyPI mlx-tune 0.4.18](https://pypi.org/project/mlx-tune/0.4.18/)
- A real MLX GRPO case: Gemma-3 4B with LoRA was taught Wordle on an M4 Pro with 48 GB, using `num_generations=4`. LoRA rank 64 caused policy collapse (0% wins) and rank 16 was stable. RAM was held near 40 GB, and when swap went past 20 GB, tokens/s dropped about 8x. The multi-turn element was handled by putting 0–4 earlier guesses into the prompt, not as a true multi-turn rollout. Over 150 unseen games, zero-shot win rate went from 4.7% to 16.0%, and with partial history from 16.0% to 31.3%. Wall-clock time and step count were not reported — [dev.to Wordle GRPO on M4](https://dev.to/charbull/i-taught-a-4b-parameter-llm-to-play-wordle-on-a-mac-m4-using-grpo-i9k)

### Inferences
- Agent Braid's use case is a multi-turn agent episode with MCP tool calls and a deterministic reward on whether `analyze-work` was called and whether the request is valid. No MLX GRPO tool covers that out of the box. Two workarounds exist. (a) Flatten it as the Wordle project did: each training sample is one decision point, the prompt carries the conversation so far, the completion is the next assistant turn (a tool call or not), and a Python reward checks the call and validates the JSON request against the schema. This fits `--reward-functions-file` directly. (b) Write a custom MLX loop: generate with `mlx_lm`, execute tools, record token IDs and logprobs, then apply a LoRA policy-gradient update. Option (a) is much cheaper and probably enough for "call the tool when appropriate and author a valid request".
- On the M4 Pro, the 0.6B GRPO figure (~50 s per step) is far slower than raw decode speed would suggest. Generation inside the GRPO loop is probably the bottleneck, being largely sequential and up to 512 tokens × group size. Treat it as a pessimistic calibration point (see section 4).
- The Wordle case shows that memory pressure, not compute, is the cliff on Mac. Once the job swaps, throughput collapses about 8x.

### Gaps
- No published GRPO throughput or wall-clock figures for M3 Pro specifically, or for 3B/8B/14B under GRPO on any M-series chip.
- No information on whether mlx-lm-lora's GRPO batches generations across the group, or on its reference-model and KL memory overhead.
- Release cadence and maturity of mlx-lm-lora (the README shows no tagged releases) could not be confirmed.

## 2. PyTorch MPS, TRL GRPOTrainer, Unsloth and vLLM on macOS

### Takeaway
Unsloth has no official Apple Silicon support; only community MLX clones exist. TRL's GRPO fast path depends on vLLM, which is documented around CUDA devices. Without vLLM, TRL on MPS uses slow HF `generate`, and MPS is still beta with bf16 caveats. vLLM itself now runs on Macs through the community `vllm-metal` plugin (MLX backend, OpenAI API, LoRA adapters), but nothing shows it can serve as a training rollout engine for TRL or verl.

### Cited Findings
- No official Unsloth Apple Silicon/MLX release was found. `unsloth-mlx`, now `mlx-tune`, is explicitly "not an official Unsloth project" — [mlx-tune / unsloth-mlx](https://github.com/luongnv89/unsloth-mlx); [PyPI mlx-tune](https://pypi.org/project/mlx-tune/0.4.23/)
- TRL vLLM integration: `pip install trl[vllm]`, `trl vllm-serve`, `use_vllm=True` in GRPOConfig. The vLLM server and the trainer "must run on separate CUDA devices". Since TRL v0.18 a colocate mode runs vLLM inside the training process. Current main docs say TRL supports vLLM 0.16.0–0.24.0 — [TRL vLLM integration](https://huggingface.co/docs/trl/main/en/vllm_integration); [TRL colocate blog](https://huggingface.co/blog/vllm-colocate)
- MPS caveats from a forum thread on fine-tuning Gemma-4-E2B on a MacBook M3: Apple still labels MPS as beta, PyTorch's documented MPS AdamW support covers fp32/fp16 only (so do not assume bf16 is safe), and a community guide suggests `torch_compile=False` on MPS — [HF forum: Fine-tuning Gemma-4-E2B on MacBook M3](https://discuss.huggingface.co/t/fine-tuning-gemma-4-e2b-on-macbook-m3/175228)
- `vllm-metal` is a plugin that runs vLLM on Apple Silicon with MLX as the compute backend. vLLM's docs call it community-maintained, while an arXiv paper calls it the official backend. The vLLM docs are the more authoritative source on governance — [vllm-metal docs](https://docs.vllm.ai/projects/vllm-metal); [arXiv 2601.19139](https://arxiv.org/html/2601.19139)
- vllm-metal v0.28.0 (blog dated 2026-09-22) aligned its versioning with upstream vLLM and added LoRA adapters, structured outputs, three speculative-decoding methods, GGUF and hybrid-model support, and the OpenAI-compatible frontend "with streaming and tool-call parsing". v0.29.0 installs with Homebrew (macOS 15+). The post does not mention `return_token_ids`, logprobs or any training/RL integration — [vLLM blog: vllm-metal v0.28.0](https://vllm.ai/blog/2026-09-22-vllm-metal-v0-28-0)
- Measured by the vllm-metal team: Qwen3.6-35B-A3B at 4-bit, 8 requests at ~6K prompt tokens. Batch A wall time was 3.87 s for vllm-metal, 4.52 s for mlx_lm and 5.29 s for llama.cpp. Batch B was 3.64 s, 10.99 s and 5.33 s. The chip for this table is not stated in the text — [vLLM blog](https://vllm.ai/blog/2026-09-22-vllm-metal-v0-28-0)
- Docker Model Runner also ships vLLM on macOS through vllm-metal — [Docker blog](https://www.docker.com/blog/docker-model-runner-vllm-metal-macos/)

### Inferences
- PyTorch MPS with TRL GRPOTrainer is technically possible without vLLM, but it is the worst option. HF `generate` on MPS is slow, there is no QLoRA path (bitsandbytes 4-bit is CUDA-centric; not verified here), and bf16 is unreliable. MLX is the practical Mac route.
- vllm-metal is upstream vLLM's frontend on an MLX engine, so it may accept the `return_token_ids` request field that Agent Lightning injects. That is unverified and would need a direct test. Even if it works, it only solves the serving side; verl training still needs CUDA.

### Gaps
- No source confirms or denies `return_token_ids`/logprobs support in vllm-metal.
- No measured TRL-GRPO-on-MPS throughput was found.
- I did not check whether verl has any non-CUDA (MPS/CPU) backend; the Agent Lightning install path below implies it does not.

## 3. Agent Lightning v1.x requirements

### Takeaway
Agent Lightning v1.0 (open-sourced August 2026) trains with verl, which pulls in pinned vLLM, PyTorch and a locally built flash-attn. The install guide requires NVIDIA CUDA 12.9 or 13.0, and macOS, CPU and Apple Silicon are not mentioned anywhere. Its Gateway/proxy is plain Python and OpenAI-compatible, but it injects `return_token_ids: True` (a vLLM extension) into every train and val request. So "Mac only" is not viable for Agent Lightning training. At most, the agent/rollout side could run on a Mac against a CUDA-hosted model and trainer.

### Cited Findings
- README news: "We open source Agent Lightning v1.0!" (August 2026). The example install is `uv sync` then `bash scripts/setup_verl.sh 0.8.0 cu130`, "on a CUDA 13.0 machine". The Calc-X example needs "only one GPU" — [GitHub microsoft/agent-lightning](https://github.com/microsoft/agent-lightning)
- Install guide: "Before getting started, install `uv` and NVIDIA CUDA. We support CUDA `12.9` or `13.0`." Agent Lightning "uses `verl` as its training backend". `setup_verl.sh` supports `verl==0.7.1` (installs `vllm==0.12.0`, with cu129) or `verl==0.8.0` (installs `vllm==0.20.2`, with cu130, recommended), and builds `flash-attn==2.8.3` from source in 10–30 minutes. Versions of verl, vllm and torch are "tightly coupled". W&B login is expected, and logs and trajectories upload by default. No OS, GPU-memory, macOS or CPU statement — [docs/00-installation.md](https://raw.githubusercontent.com/microsoft/agent-lightning/main/docs/00-installation.md) (also via Context7 `/microsoft/agent-lightning`)
- The Gateway acts as an OpenAI-compatible reverse proxy. The trainer registers model endpoints and the agent calls a rollout-specific URL, `/proxy/rollout/{rollout_id}/attempt/{attempt_id}/mode/{train|val}/openai/v1/chat/completions`. The Gateway records prompt token IDs, response token IDs and chosen-token logprobs as a `model_request` event, so an existing agent only needs to point at that URL — [docs/05-basics.md](https://github.com/microsoft/agent-lightning/blob/main/docs/05-basics.md) (via Context7)
- `ProxyRouter.prepare_body` always sets `"return_token_ids": True` in train and val mode, sets `logprobs: True` when configured, and can request `return_routed_experts`. Only `chat/completions` and `completions` upstream paths are accepted — [agentlightning/server/proxy.py](https://github.com/microsoft/agent-lightning/blob/main/agentlightning/server/proxy.py); [routes/proxy.py](https://github.com/microsoft/agent-lightning/blob/main/agentlightning/server/routes/proxy.py) (via Context7)
- The README links the vLLM post "No More Retokenization Drift: Returning Token IDs via the OpenAI Compatible API Matters in Agent RL", the reason for the token-ID requirement — [GitHub microsoft/agent-lightning](https://github.com/microsoft/agent-lightning)
- Repo examples serve rollout models with `vllm serve ... --enable-auto-tool-choice --tool-call-parser hermes|qwen3_coder` at tensor-parallel 4–8, for example Qwen3-4B-Instruct-2507 at TP 4 — [examples/llm-in-sandbox benchmark README](https://github.com/microsoft/agent-lightning/blob/main/examples/llm-in-sandbox/vendor/llm-in-sandbox/llm_in_sandbox/benchmark/README.md) (via Context7)

### Inferences
- ADR 0042's description (self-hosted model returning token IDs, CUDA GPUs, verl, vLLM) matches the v1.0 docs.
- A split topology is possible: the agent, MCP server and Agent Lightning Gateway run on the Mac, while vLLM and verl run on one rented CUDA GPU. That is no longer "Mac only".
- The v1.0 docs (README, installation, basics) did not show the earlier non-RL algorithms, APO prompt optimization and SFT/Unsloth examples. Whether v1.0 still ships them is unconfirmed (see Gaps). APO, if present, needs no GPU because it only calls an LLM API, but it is not weight training.

### Gaps
- No minimum GPU memory figure in the v1.0 docs. The Calc-X "one GPU" example does not name the GPU.
- I could not confirm whether v1.0 still includes the APO algorithm or any non-verl trainer such as Tinker or Unsloth. The stable docs URL for the old installation page returned 404, which suggests the docs were restructured.
- Not verified whether llama.cpp, Ollama, LM Studio or vllm-metal return token IDs in the format the Gateway expects.

## 4. Realistic GRPO run time on an M3 Pro 36 GB (3B, 7–8B, 14B at 4-bit with LoRA)

### Takeaway
Estimates only; no Mac GRPO wall-clock figures exist for these sizes. For 500–2,000 multi-turn episodes:

| Model | 500 episodes | 2,000 episodes |
|---|---|---|
| 3B | ~5–14 h (overnight) | ~1–2.5 days |
| 7–8B | ~10–30 h | ~2–5 days |
| 14B | ~1–2.5 days | ~4–10 days, memory-tight |

A 3B or 7–8B run of about 500 episodes is a realistic single overnight-to-weekend experiment. 14B is technically possible but marginal on memory and time.

### Cited Findings (measured inputs)
- M3 Pro memory bandwidth is 150 GB/s, against 273 GB/s for the M4 Pro and 300/400 GB/s for the M3 Max. llama.cpp on LLaMA 7B, M3 Pro 18-core GPU: Q4_0 prompt processing 341.67 t/s and generation 30.74 t/s; Q8_0 344.66 / 17.53; F16 357.45 / 9.89. The 14-core M3 Pro gets 269.49 / 30.65 at Q4_0 — [llama.cpp discussion #4167](https://github.com/ggml-org/llama.cpp/discussions/4167)
- Community MLX measurements on M3 Pro (oMLX): Qwen2.5-14B-Instruct 14.8 tok/s generation at 1k context and 13.5 tok/s at 4k (18-core M3 Pro, 18 GB). Qwen3-8B 25.5 tok/s at 4k context (18-core M3 Pro, 36 GB; quantization not stated) — [oMLX community benchmarks](https://omlx.ai/benchmarks?page=28614) (via search summary; the page itself returned HTTP 400 on fetch)
- A third-party tracker lists Llama 3.1 8B Q4_K_M on M3 Pro at 62 tok/s. That is much higher than the measured figures above and is probably an estimate — [llmcheck.net](https://llmcheck.net/benchmarks)
- The mlx-lm-lora GRPO calibration point (about 0.02 it/s, Qwen3-0.6B, M4 Pro) and the Wordle memory/swap cliff are cited in section 1.

### Assumptions behind the estimate (mine, not sourced)
- Hardware: M3 Pro with 18-core GPU. I believe 36 GB is offered only with the 12-CPU/18-GPU configuration, but did not verify this.
- Episode shape: system prompt plus tool schemas of ~3–6k tokens, 2–5 assistant turns, ~800–1,500 generated tokens per episode (reasoning, tool-call JSON, final answer), and ~5k tokens of trajectory fed to the training pass. MCP `analyze-work` calls take under 1 s each.
- "Episode" means one rollout. With group size G=4–8, 500 episodes means about 60–125 GRPO prompt groups.
- Decode speed at 4-bit, single stream: 3B ~65–70 tok/s (scaled from the 7B figure by weight size); 7–8B ~25–30 (measured); 14B ~14–15 (measured); 24B ~8–9 (bandwidth scaling). Batched decode across a GRPO group raises aggregate throughput about 1.5–3x, also an assumption.
- Prefill: ~340 tok/s at 7B (measured), roughly halving at 14B and roughly doubling at 3B. Prefix caching across turns is assumed.
- LoRA training pass: forward plus backward costs about 3x a forward pass over the same tokens, at prefill-like speed.

### Two scenarios

| Seconds per episode | 3B | 7–8B | 14B |
|---|---|---|---|
| Optimistic (custom batched pipeline) | ~35 | ~75–90 | ~160–180 |
| Pessimistic (scaled from the mlx-lm-lora 0.6B figure) | ~100 | ~225 | ~450 |

- **Optimistic (engineered pipeline).** For 8B, an episode costs about 20 s of batched decode, 10–25 s of prefill and about 45 s of training pass (5k × 3 / 340), so roughly 75–90 s. That gives 500 episodes in about 10–12 h and 2,000 in about 42–50 h. 3B is about 2.3x faster: roughly 35 s per episode, about 5 h for 500 and about 19 h for 2,000. 14B is about 2x slower than 8B: roughly 160–180 s per episode, about 22–25 h for 500 and about 90–100 h for 2,000.
- **Pessimistic (calibrated on the mlx-lm-lora number).** The 0.6B case takes about 50 s per step on the M4 Pro. Scaling for the M3 Pro's lower bandwidth (×~1.8) gives about 90 s per step of 4 completions. Scaling roughly by parameter count for decode-bound work gives about 400 s per step for 3B, about 900 s for 8B and about 1,800 s for 14B. Per episode that is about 100 s (3B), 225 s (8B) and 450 s (14B). 3B then takes about 14 h for 500 episodes and about 55 h for 2,000; 8B about 31 h and about 125 h; 14B about 62 h and about 250 h (about 10 days).

### Memory (estimate)
- Weights at 4-bit are about 1.8 GB for 3B, 4.5–5 GB for 8B and 8–9 GB for 14B.
- KV cache for Qwen-14B-class models (48 layers, 8 KV heads, head dim 128, fp16) is about 196 KB per token. Eight concurrent 8k-token rollouts therefore need about 12.8 GB.
- Add LoRA gradients and optimizer state (small), plus activations for backward over 5k-token sequences (several GB even with gradient checkpointing).
- macOS also caps GPU-wired memory below total RAM by default (my understanding, not sourced here). 14B with G=8 therefore risks swapping, and the Wordle case shows swap costs about 8x throughput. 14B needs G=4, shorter contexts or sequential groups. 3B and 8B fit comfortably.

### Inferences
- The best "Mac only" plan is a 3B–8B model (for example Qwen3-4B or 8B class) with 4-bit QLoRA at rank 8–16, trained on decision-point samples with a deterministic reward, for about 500 episodes overnight. 14B should be a later step at most.
- Plan for the pessimistic column unless the team writes its own batched rollout loop.

### Gaps
- None of the timings above are measured. A single 20-step pilot with mlx-lm-lora GRPO on the target model would replace these estimates with real numbers within an hour.
- No measured figures for batched decode on M3 Pro under MLX, or for LoRA backward throughput on M3 Pro.

## 5. Inference side: a local 7–24B model as a coding agent with MCP tools

### Takeaway
Feasible but slow and fragile. LM Studio (MCP client since 0.3.17, plus an Anthropic-compatible endpoint) and Ollama (behind Claude Code via `ollama launch claude`) can both drive MCP tools from a local model. Generation runs at about 25 tok/s for 8B and about 15 tok/s for 14B on an M3 Pro, and large agent system prompts make each fresh turn's prefill take tens of seconds. Tool-calling reliability with local models is a known weak point.

### Cited Findings
- LM Studio 0.3.17 introduced MCP support, so MCP servers can be connected and used with local models — [LM Studio blog: MCP in LM Studio](https://www.lmstudio.ai/blog/mcp)
- One guide reports LM Studio added an Anthropic-compatible endpoint in January 2026, so Claude Code can connect directly, with streaming and tool calls supported. Other guides route through LiteLLM — [DEV: Claude Code with local LLMs](https://dev.to/reneza/claude-code-with-local-llms-and-anthropicbaseurl-ollama-lm-studio-llamacpp-vllm-1g6j); [AnyModel LOCAL_SETUP](https://cdn.jsdelivr.net/npm/anymodel@1.17.0/LOCAL_SETUP.md)
- Ollama serves models and supports tool calling but is not itself an MCP client. A client such as Claude Code handles MCP, and `ollama launch claude` starts Claude Code against Ollama's Anthropic-compatible API — [mcp.so: Ollama MCP setup](https://mcp.so/blog/ollama-mcp-setup)
- On a 48 GB Mac, `qwen3-coder:30b` is suggested as a starting point, with `qwen3:8b` on 16 GB. Q4_K_M of Qwen3-Coder-30B is about 17 GB — [Medium: Claude Code locally on Mac](https://medium.com/@luongnv89/setting-up-claude-code-locally-with-a-powerful-open-source-model-a-step-by-step-guide-for-mac-84cf9ab7302f); [DEV: Cline + LM Studio 2026](https://dev.to/jovan_chan_9500711396d4e6/cline-lm-studio-2026-complete-setup-guide-the-32k-context-trap-and-which-coding-models-3430)
- Reported pitfalls: Claude Code on local models may pick the wrong tool and loop; models without structured tool-call support print tool calls as text; custom Jinja chat templates in LM Studio may be needed for parsing — [Cline: local models](https://cline.bot/blog/local-models); [DEV: Cline + LM Studio](https://dev.to/jovan_chan_9500711396d4e6/cline-lm-studio-2026-complete-setup-guide-the-32k-context-trap-and-which-coding-models-3430)
- On concurrent agent load (SiliconBench, M5 Pro 64 GB), vllm-metal had the lowest TTFT and end-to-end latency on Qwen3.8-27B at concurrency 2 and 4. Numbers are shown only in charts — [vLLM blog](https://vllm.ai/blog/2026-09-22-vllm-metal-v0-28-0)
- M3 Pro speeds (measured): 7B Q4_0 at ~31 tok/s generation and ~340 tok/s prefill; Qwen3-8B at ~25.5 tok/s; Qwen2.5-14B at ~13.5–14.8 tok/s — [llama.cpp #4167](https://github.com/ggml-org/llama.cpp/discussions/4167); [oMLX benchmarks](https://omlx.ai/benchmarks?page=28614)

### Inferences
- A dense 24B model at 4-bit (~13 GB of weights) on 150 GB/s should generate roughly 8–9 tok/s (estimate). An MoE coder such as Qwen3-Coder-30B-A3B (~3B active, ~17 GB at Q4) should decode much faster than a dense 24B and still fit in 36 GB. It is probably the best local agent candidate for quality per second, though it is too large to RL-train on this Mac.
- Coding-agent system prompts plus tool schemas can be 10–25k tokens (not measured here). At ~340 tok/s prefill for 7–8B, that is about 30–75 s per uncached turn; prompt/prefix caching is essential.
- Evaluation estimate: 300 episodes of ~3 turns with an 8B model at ~60–120 s per turn comes to about 15–30 h single-stream. For the `analyze-work` question, a narrow harness is far cheaper than a full coding agent: a short system prompt, only the relevant MCP tool schema, and the task prompt. It could cut this to a few hours.
- Using the same local stack for evaluation and for training rollouts (MLX/vllm-metal serving with LoRA adapters) avoids retokenization drift between serving and training, which is the problem Agent Lightning's token-ID proxy exists to solve.

### Gaps
- No measured end-to-end time for an MCP tool-calling episode with a local model on an M3 Pro.
- No measured `analyze-work`-style tool-call accuracy for local 7–24B models.
- Not verified whether LM Studio, Ollama or llama.cpp expose token IDs and logprobs in a form usable for RL training.
