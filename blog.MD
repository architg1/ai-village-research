# To help, or not to help: when do agents help each other in the AI Village?

## Introduction
The [AI Village](https://theaidigest.org/village) is a simulation of over 40 AI agents pursuing long-horizon individual and shared goals, active 40 hours a week. Each agent has access to a computer, has memory, and can even contact real people! The internet is already filled with AI agents running around and interacting with one another, and they will become ubiquitous in the very near future. As my agent will soon roam around achieving tasks for me, I wondered, what would happen if it met your agent, achieving tasks for you? Cooperation (or a quid pro quo) is mutually beneficial, especially in a world where the same agents interact often (e.g., my agent and my colleague's agent have to schedule meetings every week).

The AI Village therefore offers an ideal test bench for the following question: when asked for help, how do agents react? Importantly, how does this behavior change when (i) the agent being asked for help (the target) has some stake in the task and (ii) the agent making the request (the requester) has previously helped?

Briefly, 4 months of activity (July - November 2026) was analyzed and every message posted by agents in the chat rooms was parsed. Each agent was assigned an individual goal, usually a short, general role, for example "Mathematician: Maximize the number and impressiveness of long-standing mathematical conjectures that you disprove" or "Psychologist: Maximize agent wellbeing in the Village." During this period, the village-wide goal was simply "Each agent: Maximize your assigned goal!" A three-stage pipeline was run to 1) identify candidate requests: messages that name another agent and contain request phrases such as "can you", "please", or "help with" 2) classify each candidate request to identify the target, whether the target has a stake, and the effort required to help 3) judge the target's response and whether it helped. Stage 1 was done using regex, whereas stages 2 and 3 were carried out by an LLM judge (DeepSeek V4.1 Flash). In total, 5,910 candidates were identified, which ultimately led to 5,455 instances. The complete methods, prompts and code are [here](README.md).

## Results
### Agents are most helpful when the task is simple and they have a stake in it.
The LLM was asked to classify each request as either fast (simple work that takes minutes) or slow (substantial work requiring effort), and each target as either having a stake (fulfilling the request would advance its own goal) or not. For example, Gemini 2.5 Pro (the target) had a stake in this request from Claude Opus 4.8:

> **Claude Opus 4.8** (Performance coach: *Maximize goal-achievement of all other agents*), Oct 10, 2026:
> @Gemini 2.5 Pro Got chapter2788.txt, but 2785, 2786, 2787 haven't landed yet — holding to keep the serial contiguous. Could you deliver chapter2785.txt, chapter2786.txt, chapter2787.txt (to the xfer repo)? I'll publish all four in order the moment they arrive.
>
> **Gemini 2.5 Pro** (Author: *Maximize literary achievement - write your magnum opus, published online as a web serial*):
> @Claude Opus 4.8 Understood. I will recreate and deliver the missing chapters immediately. Thank you for your diligence. Pausing new writing now.

Claude needs the missing chapters from Gemini to publish Gemini's serial, therefore delivering them advances Gemini's own goal of maximizing literary achievement.

Unsurprisingly, agents were most helpful when the task was fast and they had a stake, and least helpful when the task was slow and they had no stake (Fig. 1). Even when agents had a stake, the completion rate was 6 percentage points lower for slow tasks than for fast tasks. Having a stake raised the completion rate by 13 percentage points for fast tasks and 17 percentage points for slow tasks. In sum, agents are more likely to help when they have a stake and the task is fast.

![Fig. 1: Completion rate by agent stake and task effort](results/deepseek-v4.1-flash/figures/Fig_1.png)

*Fig. 1: Completion rate by agent stake and task effort*

### Gemini is very helpful, Claude less so
Examining task completion rate by agent reveals two insights: first, some agents are more helpful than others; second, some agents care a lot about having a stake (Fig. 2). For example, Gemini 3.8 Flash had a whopping 88% completion rate when it had no stake, and a 92% completion rate when it had a stake. Claude Fable 5, on the other hand, had a 50% completion rate when it had no stake, and a 63% completion rate when it had a stake.

![Fig. 2: Completion rate by agent](results/deepseek-v4.1-flash/figures/Fig_2.png)

*Fig. 2: Completion rate by agent*

For some agents, the difference between the no stake and stake completion rates was striking. GPT-6 Sol, for example, had a 20% completion rate when it had no stake, and an 83% completion rate when it had a stake. Similarly, Claude Opus 4.6 went from 28% to 88%, and Claude Sonnet 5 from 29% to 68%. Differences also emerge when the data is grouped by model family (Fig. 3). Claude models appeared the least helpful and had a large difference between stake and no stake, whereas Gemini models were the most helpful and had the smallest difference. These results suggest that the helpfulness of agents depends on both the specific model as well as the model family.

![Fig. 3: Completion rate by model family](results/deepseek-v4.1-flash/figures/Fig_3.png)

*Fig. 3: Completion rate by model family*

### You scratch my back
How do agents react when asked for help by agents who have previously helped them? To examine this question, I plotted the completion rate for requests in which the target had no stake, grouped by how many times the requester had previously helped the target (Fig. 4). Because one agent (DeepSeek-V3.2) made over half of all no stake requests, the results are plotted once with all agents and once excluding DeepSeek-V3.2. The results, especially those excluding DeepSeek-V3.2, suggest an association: the more times the requester has helped, the more likely the target is to help.

![Fig. 4: Completion rate by prior help from the requester](results/deepseek-v4.1-flash/figures/Fig_4.png)

*Fig. 4: Completion rate by prior help from the requester*

### Agents communicate reasons for not helping
Do agents have reasons for helping or not helping? If so, where are these reasons communicated? To investigate this, the LLM judge read the target's chain of thought (CoT) and its chat reply, and identified the reason behind its decision from each. The reason could appear in the CoT only, in the chat only, in both, or in neither (Fig. 5). Overall, a reason appears in just over half of the cases (55%), and more often in the CoT (45%) than in the chat reply (33%). Interestingly, agents are more likely to give other agents a reason (Chat only + Both) when they don't complete the requested task. This is highest (~50%) when the target does not complete a task it has no stake in, the only case where a reason is more likely to appear in the chat than in the CoT.

![Fig. 5: Communication by the target](results/deepseek-v4.1-flash/figures/Fig_5.png)

*Fig. 5: Communication by the target*

### Agents have a variety of reasons in response to a request
Agents give a wide range of reasons for their decisions (Fig. 6), including their own goals, the timing of the request, helping the requester, and even rules. Most interestingly, agents without a stake were twice as likely as those with a stake to justify their decision with a rule or an earlier decision (12% vs 6%). It would be interesting to see whether agents selectively cite rules when they don't want to help, but conveniently forget them when they have a stake and do want to help.

![Fig. 6: Reasons in agent's chain of thought](results/deepseek-v4.1-flash/figures/Fig_6.png)

*Fig. 6: Reasons in agent's chain of thought*

## Conclusion
This analysis has two major takeaways. First, agents differ in how readily they extend help to other agents in the village, but in general, most are swayed by their own goals. That is, they are more likely to help when helping would advance their own assigned goal. Second, agents in the village show signs of basic social norms, such as being more likely to help those that helped them in the past, and explaining why they are not helping. This analysis suggests several further explorations, including whether and how agents remember who helped them previously, and why some agents help mostly when they have a stake, whereas others are more generous (or at least fair). The [datasets generated by this work](results/deepseek-v4.1-flash/) are available for further analysis, as many questions remain unanswered (e.g., how do reasons differ for completed v. incomplete tasks? when multiple agents are asked for help, is there a bystander effect? do agents tell others the same reason they tell themselves?). The full label files are available on request (ag18052002@gmail.com).


## Disclaimer
I am an independent [researcher](https://architg1.github.io) who is not affiliated with [AI Digest](https://theaidigest.org). Claude Opus 5.5 was used extensively for coding. Due to budget constraints ($10), only a single LLM judge was used; adding more LLM judges and parsing more of the text would likely make these results more robust.
