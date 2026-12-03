# Cloud scenarios and costs for GRPO/RL fine-tuning on Modal, Hugging Face and Roboflow

Research date: 2026-11-30. All provider prices below were read from the live pages on that date (Modal pricing cached by the scraper 2026-11-30; HF pricing cached 2026-11-30; Roboflow pricing cached 2026-11-30) unless stated otherwise. Prices are USD as published. EUR figures use an ASSUMED rate of 1 USD = 0.92 EUR (not sourced; verify before quoting). Every GPU-hour figure for our own experiment is an ESTIMATE derived in the Inferences sections, not a measurement.

## Modal: GPU prices, free credits, how to run TRL/verl/vLLM, volumes, GRPO examples

### Takeaway
Modal bills GPUs per second with no idle charge; H100 is about USD 3.95/h, H200 USD 4.54/h, A100-80GB USD 2.50/h, L40S USD 1.95/h, and the Starter plan includes USD 30/month free compute. It runs arbitrary Python containers (so TRL, verl, vLLM, Unsloth all fit), but functions are preemptible by default and EU region pinning costs 1.15x to 1.75x.

### Cited Findings
- Per-second GPU prices (converted to per hour by multiplying by 3,600): B300 USD 0.001972/s (~USD 7.10/h); B200 USD 0.001736/s (~USD 6.25/h); H200 SXM USD 0.001261/s (~USD 4.54/h); H100 SXM5 USD 0.001097/s (~USD 3.95/h); RTX PRO 6000 USD 0.000842/s (~USD 3.03/h); A100 80 GB USD 0.000694/s (~USD 2.50/h); A100 40 GB USD 0.000583/s (~USD 2.10/h); L40S USD 0.000542/s (~USD 1.95/h); A10 USD 0.000306/s (~USD 1.10/h); L4 USD 0.000222/s (~USD 0.80/h); T4 USD 0.000164/s (~USD 0.59/h). No "A10G" line is listed any more, only "A10". — [Modal pricing](https://modal.com/pricing)
- CPU is billed separately at USD 0.0000131 per physical core per second (~USD 0.047/core/h) and memory at USD 0.00000222 per GiB per second (~USD 0.008/GiB/h); volumes USD 0.09/GiB/month with 1 TiB/month free; egress USD 0.04/GiB. — [Modal pricing](https://modal.com/pricing)
- Plans: Starter USD 0 + compute, USD 30/month free credits, 10 GPU concurrency, log retention 1 day; Team USD 250/month + compute, USD 100/month credits, 50 GPU concurrency, 30-day logs. Academic grants up to USD 10k credits; startup credit grants exist. — [Modal pricing](https://modal.com/pricing)
- "Region selection: 1.15 - 1.75x base prices"; "Non-preemptible execution: 3x base prices". Functions are preemptible by default ("while interruptions are rare, they can happen"). Sandboxes are billed at the non-preemptible 3x rate for CPU and memory. — [Modal pricing](https://modal.com/pricing)
- Billable time includes application load time and a default 60 s keep-alive after the last input. — [Modal pricing](https://modal.com/pricing)
- Modal states it supports "model training & fine-tuning" for anything containerizable in Python. — [Modal pricing FAQ](https://modal.com/pricing)
- A Modal marketing page states Modal "provides runnable, maintained examples" for GRPO with verl (`/docs/examples/grpo_verl`) and with TRL GRPOTrainer (`/docs/examples/grpo_trl`). — [Modal: Best compute for RL fine-tuning (GRPO)](https://modal.com/resources/best-compute-rl-fine-tuning-reasoning-models-grpo); however, on 2026-11-30 both example URLs redirected to a different example, "Painting flowers with code", which uses a `modal_dojo` library (`Qwen3_5_4B` base model, `Qwen3_6_27B` judge, `TrainConfig`, `Sandbox`), `--num_rollouts` default 100, `save_interval=50`, and renders rewards inside a Modal Sandbox with `block_network=True`. GPU type/count and runtime were not stated on the page. — [Modal example: paint_flowers](https://modal.com/docs/examples/paint_flowers)

### Inferences
- The redirect means the standalone verl/TRL GRPO examples may have been replaced by an RL helper library (`modal_dojo`); I could not find public docs for `modal_dojo` (search returned nothing relevant). Treat "turnkey GRPO on Modal" as plausible but to be verified by cloning `modal-labs/modal-examples`.
- Practical cost of a GPU container on Modal is GPU list price plus roughly 10 to 25 percent for CPU and RAM (e.g. 8 cores + 64 GiB adds about USD 0.38 + 0.51 = ~USD 0.89/h).
- Because functions are preemptible, a multi-hour GRPO run must checkpoint LoRA adapters and optimizer state to a Modal Volume; paying 3x for non-preemptible is not worth it for an experiment.
- The USD 30/month Starter credit covers roughly 6 to 7 H100-hours, which is enough for a 3B full run or a 7–8B pilot (see cost section).
- Running the deterministic reward and the `analyze-work` MCP server inside a Modal Sandbox per rollout is possible, but Sandboxes bill CPU/RAM at 3x; a cheaper pattern is to run the MCP server as a sidecar process inside the GPU container.

### Gaps
- No measured runtime/cost published on Modal's own GRPO example pages (the pages now redirect).
- `modal_dojo` documentation, supported models and LoRA support not found.
- Whether the GPU price also carries the 3x non-preemptible multiplier (the plan table says "3x base prices" without restricting it to CPU/RAM) is ambiguous.

## Hugging Face: Jobs, Spaces GPU, Inference Endpoints, AutoTrain; TRL GRPO; arbitrary containers

### Takeaway
HF Jobs is the right HF product: it runs any Docker image (including the official `huggingface/trl` image) on per-minute billed GPUs with CPU/RAM included, but it offers no H100; the top single GPU is an H200 at USD 5.00/h and the A100 80 GB is USD 2.50/h. Spaces GPU and Inference Endpoints are for apps and serving, not for training runs.

### Cited Findings
- Jobs GPU flavors and hourly prices (CPU, RAM included): T4 small USD 0.40, T4 medium USD 0.60; 1x L4 USD 0.80; 4x L4 USD 3.80; 1x L40S (48 GB) USD 1.80; 4x L40S USD 8.30; 8x L40S USD 23.50; A10G small USD 1.00; A10G large USD 1.50; 2x A10G large USD 3.00; 4x A10G large USD 5.00; A100 large (80 GB, 12 vCPU, 142 GB RAM) USD 2.50; 4x A100 USD 10.00; 8x A100 USD 20.00; H200 (141 GB, 23 vCPU, 256 GB RAM) USD 5.00; 2x H200 USD 10.00; 4x H200 USD 20.00; 8x H200 USD 40.00; RTX PRO 6000 (96 GB) USD 2.75; 2x USD 5.50; 4x USD 11.00; 8x USD 22.00. — [HF Jobs pricing and billing](https://huggingface.co/docs/hub/en/jobs-pricing)
- Jobs are "billed by the minute", only while Starting or Running (no cost during build); a failing job is auto-suspended; default timeout is 30 minutes and must be raised for long runs (`--timeout 3h`). Jobs require a positive credit balance; monthly compute credits included with PRO, Team or Enterprise count toward that balance. — [HF Jobs pricing and billing](https://huggingface.co/docs/hub/en/jobs-pricing)
- "Jobs runs on a Docker image from Hugging Face Spaces or Docker Hub, so you can also specify any custom image"; TRL documents a multi-GPU GRPO job: `hf jobs run --flavor l4x4 --timeout 30m --secrets HF_TOKEN --volume ./my-project:/code huggingface/trl -- torchrun --nproc_per_node 4 /code/train_grpo.py`. — [TRL: Training with Jobs](https://huggingface.co/docs/trl/main/en/jobs_training)
- A third-party analysis on HF states "HF Jobs has no H100; the H200 costs $5.00 per hour". — [harness-leaderboard benchmark-candidates (HF Space doc)](https://huggingface.co/spaces/joelniklaus/harness-leaderboard/resolve/a3423eb24f115a0a32e53316e26b7aa54f7690a1/docs/benchmark-candidates.md?download=true)
- Spaces hardware uses the same price list as Jobs (shared "Spaces and Jobs Hardware" table), plus free CPU Basic and free ZeroGPU ("dynamic", Nvidia RTX Pro 6000 Blackwell, up to 96 GB). PRO is USD 9/month and gives 8x ZeroGPU quota and USD 2 of monthly Inference Providers credit. Note the pricing page lists the L40S rows with accelerator "Nvidia L4", an apparent typo. — [HF pricing](https://huggingface.co/pricing)
- Inference Endpoints (dedicated serving) GPU prices: L40S USD 1.80/h, A100 80 GB USD 2.50/h, H200 USD 5.00/h, B200 USD 9.25/h, RTX PRO 6000 USD 2.75/h. — [HF pricing](https://huggingface.co/pricing)
- Private repo storage USD 18/TB/month (base tier). — [HF pricing](https://huggingface.co/pricing)

### Inferences
- For our use case HF Jobs is functionally equivalent to Modal (container + GPU + timeout), with simpler billing (CPU/RAM included) and per-minute granularity. LoRA adapters can be pushed to a private Hub repo as checkpoints.
- Missing H100 matters little: the A100 80 GB at USD 2.50/h is the price-efficient choice for 7–14B; the H200 at USD 5.00/h fits 24B on one GPU.
- ZeroGPU is quota-based and dynamically allocated; it is unsuited to multi-hour training (inference, not verified in docs).
- Inference Endpoints could host the frozen evaluation model, but for 300-prompt evaluation it is cheaper to run vLLM inside the same Job.

### Gaps
- AutoTrain current status and pricing were not researched (no source retrieved).
- Amount of monthly compute credit included with PRO/Team usable for Jobs was not stated on the pages read.
- Multi-node Jobs support (for verl across nodes) not checked.

## Roboflow: does it offer LLM/RL training?

### Takeaway
No. Roboflow is a computer-vision platform (dataset labeling, hosted training of vision architectures such as RF-DETR/YOLO, vision inference); it has no LLM fine-tuning or RL training product and does not fit this experiment.

### Cited Findings
- Tagline "One platform to deploy visual intelligence"; cloud inference catalog lists RF-DETR, YOLO26, YOLOv8, SAM 3 and Qwen3-VL (inference only, billed in credits; Qwen3-VL "GPU Time 500 seconds" per credit). — [Roboflow pricing](https://roboflow.com/pricing)
- Plans: Free tier USD 0 with 10 credits/month ("Enough to train ~30 models or run 80,000 inferences"); Core USD 39/month for 20 credits; extra prepaid credits from USD 4, on-demand USD 6. "Model Training of dozens of model architectures" refers to vision models. — [Roboflow pricing](https://roboflow.com/pricing)
- Privacy: "New workspaces allow data licensing and model training on private projects by default"; opting out is free in Settings; Enterprise data is never included. — [Roboflow pricing FAQ](https://roboflow.com/pricing)

### Inferences
- Roboflow should be listed as "evaluated, not applicable"; the default data-licensing setting would also be a concern if code context were ever uploaded.

### Gaps
- None material; no LLM training offering was found.

## Typical GPU-hours for GRPO LoRA runs and cost ranges per provider (3B, 7–8B, 14B, ~24B)

### Takeaway
Published tool-use GRPO work reports hardware but rarely wall-clock hours; ToolRL used 2x A100 80 GB per run and Bespoke Labs used 4x H200 for a 7B multi-turn tool-use run. Under stated assumptions, a 1,000–2,000-episode experiment is small: a pilot costs roughly USD 3–50 and a full run with realistic iteration roughly USD 30–600 depending on model size, on either Modal or HF Jobs.

### Cited Findings
- ToolRL (GRPO for tool calling): verl framework, "2 A100 (80G) GPUs per run", 4K training data points, train batch 512, 4 rollouts per query, max prompt 2048, max response 1024, 15 epochs, vLLM rollout with GPU memory utilization 0.6, KL removed; models Qwen2.5-Instruct series and Llama-3.2-Instruct. Wall-clock time not reported in the retrieved passages. — [ToolRL, arXiv 2504.13958](https://arxiv.org/html/2504.13958)
- Bespoke Labs: GRPO on Qwen2.5-7B-Instruct for multi-turn tool use (BFCL subset), 100 training samples, 1,600 steps (100 epochs), "4x H200 141GB (3 for training, 1 for vLLM inference)", eval improved from 55% to 78%; training time and LoRA vs full fine-tune not stated. — [Bespoke Labs blog (2025-04-15)](https://bespokelabs.ai/blog/improving-multi-turn-tool-use-with-reinforcement-learning)
- Unsloth publishes a GRPO notebook that trains a 14B Qwen2.5 LoRA adapter on "a consumer GPU (24 GB)". — [Unsloth GRPO Colab](https://colab.research.google.com/drive/1tXhBxaOW7NAHeOF7mtjyif5J1VCqy-zt?usp=sharing)
- Unsloth's Daniel Han states vLLM inference is "96% of the entire RL run" in their GRPO setups. — [X post](https://x.com/danielhanchen/status/1993381372795535828)
- Secondary source: "Typical RL training for reasoning models takes 20-100 hours on 8x H100 GPUs" (QeRL write-up; long-reasoning runs, much larger than ours). — [Neurohive on QeRL](https://neurohive.io/en/state-of-the-art/qerl-2/)
- Caveat from a controlled study (snippet only): "SFT with LoRA achieves the highest accuracy in 15 settings, while GRPO performs best in only 2" for tool-calling agents. — [SFT or RL for Tool-Calling Agents?, arXiv 2609.17848](https://arxiv.org/html/2609.17848v1)

### Inferences
Assumptions (all mine, unverified): an "episode" is one multi-turn rollout of 3–6 turns, ~1,000 generated tokens and ~6K context tokens; GRPO group size G = 8; LoRA rank 16–64; vLLM colocated or on a second GPU; relative speed A100 ≈ 0.55x H100, H200 ≈ 1.15x H100, L40S ≈ 0.45x H100; GPU-hours scale roughly with parameter count; analyze-work reward is CPU-cheap.

Two run sizes:
- Pilot = ~2,000 rollouts (≈250 prompts x 8) + 300-prompt evaluation.
- Full = ~16,000 rollouts (≈2,000 prompts x 8) + evaluation x 3 seeds.
- "Realistic" = full run x 2.5 for setup, debugging, failed runs and hyperparameter retries.

Estimated H100-equivalent GPU-hours (ESTIMATES):

| Model | Suggested GPU | Pilot | Full | Realistic (x2.5) |
|---|---|---|---|---|
| 3B (e.g. Qwen 3B/4B class) | 1x L40S / A10 24 GB | 0.7–1.5 | 3–6 | 8–15 |
| 7–8B | 1x A100 80 GB or H100 | 1.5–3 | 8–15 | 20–40 |
| 14B | 1x H100/H200 (or A100 80 GB, slower) | 3–6 | 16–30 | 40–75 |
| ~24B (e.g. Mistral/Devstral Small 24B) | 1x H200 141 GB or 2x H100 | 5–10 | 28–55 | 70–140 |

Estimated cost in USD (EUR at assumed 0.92), compute only:

| Model / run | Modal (GPU list + ~15% CPU/RAM) | HF Jobs | RunPod/Vast (comparison) |
|---|---|---|---|
| 3B pilot | ~USD 3–7 (EUR 3–6), covered by USD 30 free credit | ~USD 3–6 (L40S USD 1.80/h) | ~USD 2–4 |
| 3B full | ~USD 14–28 (EUR 13–26), mostly within free credit | ~USD 11–22 | ~USD 6–15 |
| 3B realistic | ~USD 35–70 (EUR 32–64) | ~USD 30–60 | ~USD 16–35 |
| 7–8B pilot | ~USD 7–14 (EUR 6–13) | ~USD 7–14 (A100 USD 2.50/h) | ~USD 3–8 |
| 7–8B full | ~USD 36–68 (EUR 33–63) on H100 | ~USD 36–68 (A100 or H200) | ~USD 16–40 |
| 7–8B realistic | ~USD 90–170 (EUR 83–156) | ~USD 90–170 | ~USD 40–100 |
| 14B pilot | ~USD 14–28 (EUR 13–26) | ~USD 13–26 (H200) | ~USD 6–15 |
| 14B full | ~USD 70–135 (EUR 64–124) | ~USD 70–130 | ~USD 32–80 |
| 14B realistic | ~USD 180–340 (EUR 166–313) | ~USD 175–325 | ~USD 80–200 |
| 24B pilot | ~USD 22–45 (EUR 20–41) | ~USD 22–45 (H200) | ~USD 10–25 |
| 24B full | ~USD 125–250 (EUR 115–230) on H200 | ~USD 120–240 | ~USD 55–140 |
| 24B realistic | ~USD 310–620 (EUR 285–570) | ~USD 305–600 | ~USD 140–350 |

Derivation examples: 8B full = 8–15 H100-h x USD 3.95 = USD 32–59, +15% = ~USD 36–68; on HF A100 = (8–15)/0.55 = 14.5–27 h x USD 2.50 = USD 36–68. 24B full on Modal H200 = (28–55)/1.15 = 24–48 h x USD 4.54 = USD 110–218, +15% ≈ USD 125–250.

Other inferences:
- Modal and HF Jobs land within about 10 percent of each other for this workload; HF is cheaper per useful hour on A100 (CPU/RAM included), Modal is cheaper on H100/H200 and gives USD 30/month free.
- RunPod/Vast are roughly 40–55 percent cheaper for the same GPU but require managing pods, storage and teardown yourself.
- If vLLM is 90+ percent of run time (Unsloth's claim), cost is dominated by rollout generation, so prefix caching of the long multi-turn context and short generations matter more than the training GPU.
- verl (needed by Agent Lightning v1.x) assumes a Ray cluster and typically 2+ GPUs; TRL or Unsloth on 1 GPU is cheaper for a 3B–8B pilot. A 24B run with verl most likely needs 2x H100/A100-80 or 1–2x H200.
- Given the 53/300 baseline, the experiment is a pilot-scale question; a 3B or 8B pilot under USD 15 can show whether reward curves move before paying for 14B/24B.

### Gaps
- No source reported measured wall-clock hours for a GRPO LoRA tool-calling run of this size; all GPU-hour figures are estimates and could be off by 2–3x.
- Agent Lightning v1.x GPU requirements and published runtimes were not researched in this pass.
- No measured vLLM throughput for 14B/24B multi-turn agent rollouts was retrieved.
- USD to EUR rate not sourced.

## Cheaper comparison options (RunPod, Lambda, Vast.ai)

### Takeaway
Marketplace and neo-cloud GPUs are cheaper than Modal or HF for H100/A100 time, but you manage the machine yourself.

### Cited Findings
- RunPod H100 PCIe USD 2.89/h Secure Cloud, from USD 1.99/h Community Cloud, billed per second. — [RunPod pricing](https://www.runpod.io/pricing)
- RunPod H100 SXM USD 4.39 Secure, from USD 2.69 Community; A100 SXM USD 2.19 Secure, from USD 1.39 Community; Lambda A100 SXM 40 GB USD 1.99/h; Vast.ai has no fixed price (hosts set rates). — [Shattered.io comparison (secondary)](https://shattered.io/cloud-gpu-providers-runpod-vs-vast-ai-vs-lambda-vs-coreweave-vs-aws-2026/)
- Vast.ai live H100 SXM "from $1.73/hr, median $1.97/hr". — [Vast.ai pricing](https://vast.ai/pricing)
- On 22 November 2026: RunPod H100 USD 1.99–4.39/h, A100 80 GB USD 1.19–2.19/h; Vast H100 USD 1.49–4.73/h on demand; Lambda H100 USD 3.79–4.89/h billed per minute. — [PromptQuorum comparison (secondary)](https://www.promptquorum.com/local-llms/cloud-gpu-rental-comparison-2026)
- RunPod H200 USD 4.59/h, H100 SXM USD 3.29/h vs HF Jobs H200 USD 5.00/h (secondary). — [ay-robots blog](https://www.ay-robots.com/blog/en/running-a-robot-lab-on-a-small-budget)

### Inferences
- Secondary sources disagree slightly on RunPod H100 SXM (USD 3.29 vs 4.39 Secure); live pages should be checked at purchase time.
- Vast.ai community hosts are third-party machines, which is a weaker privacy posture for rollouts containing code context.

### Gaps
- Lambda's own pricing page was not scraped directly.

## Data and privacy considerations (rollouts include code context)

### Takeaway
Modal documents sandboxed containers, encryption and short retention (inputs/outputs up to 7 days, logs 1 day on Starter); HF Jobs retention terms were not found; Roboflow licenses private data by default unless you opt out. Using public or synthetic repos for rollouts avoids most of the issue.

### Cited Findings
- Modal: "Each container runs in its own sandbox, isolated from the host, using primitives like gVisor or microVMs"; "Your data is encrypted in transit and at rest"; inputs and outputs kept "Up to 7 days, then deleted"; request/response payloads "Not stored"; logs "1 day on Starter, 30 days on Team, configurable on Enterprise"; SOC 2 Type II report via Trust Center; user code is out of HIPAA scope. — [Modal security and privacy](https://modal.com/docs/guide/security)
- Modal: HIPAA, audit logs and SSO only on Enterprise; region selection costs 1.15–1.75x. — [Modal pricing](https://modal.com/pricing)
- HF Jobs keeps job logs retrievable via `hf jobs logs`; Enterprise orgs can restrict who can run and view Jobs. — [HF Manage Jobs](https://huggingface.co/docs/hub/jobs-manage); [HF Jobs pricing](https://huggingface.co/docs/hub/en/jobs-pricing)
- HF published a post titled "Anatomy of a Frontier Lab Agent Intrusion", describing penetration of HF infrastructure through its dataset processor (title and snippet only, not read in full). — [HF blog](https://huggingface.co/blog/agent-intrusion-technical-timeline)
- Roboflow: new workspaces allow data licensing and model training on private projects by default; opt-out free. — [Roboflow pricing FAQ](https://roboflow.com/pricing)

### Inferences
- If rollouts only touch Agent Braid's own public repository or synthetic fixtures, exposure is low on any provider; private customer code would argue for Modal (documented retention) or a self-managed RunPod Secure Cloud pod, and against Vast.ai community hosts.
- Keep training data and adapters in a private HF repo or Modal Volume and delete after the experiment; keep prompts/rollouts out of logs to stay within short log retention.

### Gaps
- HF Jobs data retention, region and whether job data is used by HF were not found in the pages read.
- Modal's EU data region specifics and whether Modal staff can access customer data were not stated on the security page.
