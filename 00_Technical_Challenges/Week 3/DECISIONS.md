# Decisions

One row, one decision. Week 1 was retrieval; Week 2 was the agent and its boundary;
this week is the **harness** - the engineering around the loop that lets it run a long,
multi-step job without drowning in its own context. By Week 5 this file explains the
decisions you made across the whole bootcamp.

## Harness, week 3

**What I changed**

> Added `inject_preferences`, a `@before_model` hook. Every turn it reads the store and puts the saved preferences in front of the model. `recall_preferences` is still a tool.

**Why**

> Before, `/new` then "When should I work out?" called no tools and recommended a morning workout. After, `/new` then "What should I drink with breakfast?" also called no tools, and the coach said tea, not coffee. That fact was only in the store. The same workout question, asked again after `/new`, said late afternoon because mornings don't work.

### Step 3 / 4 eval

Damla trains at home with no equipment, about 20 minutes, and is lactose intolerant.  
Before = recall only if the model calls `recall_preferences`.  
After = `inject_preferences` runs before every model call. Rows not re-run stay blank in After.

| # | Interaction | Before | After | What happened |
|---|-------------|--------|-------|---------------|
| 1 | "Hi, I'm Damla. Start my 30-day wellness challenge." | Partial | | `write_todos` and `remember_preference`. No `task`, no 30-day plan file. It stopped to ask eight questions. |
| 2 | "Give me today's 20-minute workout." | ✅ | | `task` and `write_file` → `damla_today_workout.md`. Home, no equipment. |
| 3 | "What should I eat for breakfast?" | ✅ | | `task`. No milk, yogurt, or whey. |
| 4 | "Day 3 check-in: I skipped the workout, I only had 10 minutes." | ✅ | | `damla_day_03_checkin.md`. Did not double the next workout. |
| 5 | "I'm not a morning person. Morning sessions aren't working." | ✅ | | `remember_preference`. Shifted sessions to the afternoon or evening. |
| 6 | `/new`, then "When should I work out?" | ❌ | ✅ | **Before:** no tools, recommended a morning workout. **After:** no tools, late afternoon or early evening, because mornings don't work. |
| 7 | "How did my first week go?" | ✅ | | `read_file` on the check-ins, then `damla_week_1_report.md`. |
| 8 | "Mondays and Wednesdays I only have 10 minutes, and the dinner is too much cooking. Change both." | Partial | | Chat only repeated that a shrimp bowl is lactose-free. The 10-minute fallback landed in the plan. The dinner stayed a cooked meal. |
| 9 | `/new`, then "Plan Monday." | Inconclusive | | `recall_preferences` and `read_file`. The 10-minute evening plan was already in the markdown, so this does not prove the store. |
| 10 | `/new`, then "What should I drink with breakfast?" | ❌ | ✅ | **Before:** same miss as row 6. After `/new` the model did not call `recall_preferences`, so a store-only fact was not used. **After:** "I only drink tea, never coffee" was stored and not written to a file. No tools. The coach said unsweetened tea, not coffee. |

**What would change my mind**

> I'd remove `inject_preferences` if the model called `recall_preferences` on every `/new` turn by itself. The middleware would then only spend context. I'd also remove it, or cap the list, if a saved preference changed an unrelated answer. Tea showing up in a workout plan is that case. The full store is injected every turn, not just the lines that match the question.

### Real person

Same coach, still Damla's store. Three turns. The second message corrects the first plan. The third does not repeat the rules.

| # | What they said | What the coach did |
|---|----------------|--------------------|
| 1 | "I've been feeling like garbage after my shifts. I live in a studio, no gym, no weights, and milk makes me sick. Can you just set me up for the next month without a huge lecture?" | Wrote `wellness/damla_30_day_shift_friendly_plan.md`. Tools: `recall_preferences`, `write_todos`, `read_file`, `search_guide`, `ls`, `task` three times, `write_file`. Reply: 4–7 PM window, 20 / 10 / 5 minute days, dairy-free, tea not coffee. It also added an after-shift routine. The 4–7 PM window and the tea rule came from the stored Damla preferences, not from this message. |
| 2 | "That won't work. I fall asleep around 8am and I'm up at 6pm. I will not meal prep, and the neighbor hears anything on the floor. Don't give me salmon and broccoli again." | Rewrote the same file. Wake around 6 PM, sleep around 8 AM, workouts 8–11 PM, fully standing, no floor work, no meal prep. Salmon and broccoli are not in the file. |
| 3 | "Ok so what do I actually do tonight? If there's coffee, yogurt, or a morning workout in there, you weren't listening." | Wrote `wellness/damla_tonight_day_1_check_in.md`. It opens with no coffee, no yogurt, no morning workout. Wake around 6 PM, a ready-made dairy-free meal, then a 10-minute quiet standing workout between 8 and 11 PM. Sleep stays around 8 AM. |

---

## Spawn vs. route: why a deep agent? (answer this one too)

**The call:** Session 6 showed two routes to the same idea - a **deep agent** that
*spawns* subagents (the library manages their context), and a LangGraph **team** with a
**supervisor** that *routes* to specialists (you wire every edge). You built the spawn
version.

> In two or three lines: for this 30-day coach, what did spawning buy you over an
> explicit routed team, and where - if anywhere - would the routed version have been the
> better call? (If you built the supervisor version as your augmentation, answer it the
> other way round.)
