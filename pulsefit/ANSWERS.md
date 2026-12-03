# Part 3: Short Questions

## 1. In January, 30% of members suddenly show as "at risk". What could explain this, and how would you find out?

My first suspicion is that the score is correct about the *numbers* but wrong about the *meaning*. My score compares the last 4 weeks with the 8 weeks before. In January the baseline window is November and December, and the recent window is mid-December to mid-January. Holidays, travel and bad weather pull many people's visits down at once, so a mass drop is more likely a calendar effect than 30% of members deciding to quit. There is a second, opposite pattern: gyms usually get a December lull and then a January surge of new members, so the baseline for the people who joined in October and November looks inflated by their early enthusiasm.

Other explanations are on the data side. A check-in system outage, a gym that changed its door scanners, or a bug in how visits are imported would all look like a sudden mass drop. A deploy that changed the scoring thresholds would do the same.

How I would find out, in order of cost:
1. **Is it one place or everywhere?** Split the at-risk members by gym, coach, plan and join date. A single gym or one day with zero check-ins points to a data or hardware problem. Everyone dropping together points to the calendar.
2. **Look at raw visits.** Plot total check-ins per day for the last 6 months. A sudden cliff on one date is a data issue. A smooth dip over the holidays is seasonal.
3. **Compare with last year**, if we have it: did the same 30% appear last January, and how many of them actually cancelled?
4. **Replay the old scores.** Recompute scores for past dates with the same code and see if the at-risk share moves with the calendar.
5. **Check what happened next.** After 4-6 weeks, how many of the flagged members really left? If most came back in late January, the flag was seasonal.

If it is seasonal, I would change the design instead of just explaining it: compare each member with the same period last year where it exists, or compare them against the gym-wide trend (a member whose visits fell 30% when everyone fell 30% is not drifting relative to others). I would also show managers a banner like "gym-wide visits are down 25%, scores may be inflated" so coaches are not flooded with calls.

## 2. A coach says the list is unfair because their members are shift workers who visit at irregular times. How do you respond, and would you change the design?

I would start by agreeing that the concern is real, and by asking for examples rather than defending the score. A coach knows things the data does not, so this is useful feedback.

The first version of my design already tries to handle it: "time since last visit" is compared to the member's *own* usual gap, not a fixed number of days. A shift worker who visits every 7 days is not flagged at day 8, but a regular who visits every 2 days is flagged at day 8. The seeded demo data includes shift workers (irregular gaps of 4 to 10 days), and all of them stay Low. But the visit-count signal can still hurt them: a rota change for a month can look like a drop. So I would not claim the score is fair, I would test it. I would pull the coach's real list, mark which members the coach thinks are shift workers, and see how many are flagged and what the stated reasons are.

Design changes I would consider:
- **Coach override:** let a coach mark "known irregular schedule" or "on a rota change / travelling" on a member, which lowers the weight of the visit-drop signal for a set period and is visible to management. This keeps the human judgment in the loop.
- **Longer window for irregular members:** use 8 weeks instead of 4 when the member's visit gaps vary a lot.
- **Show the reason, not only a score:** the coach can quickly see "visits down 40% but usually every 9 days" and decide for themselves. A transparent reason is the best answer to "this is unfair".
- **Measure it:** track the false-flag rate (flagged but did not leave) by schedule type. If irregular members are flagged much more and leave less, the design has a bias that needs fixing.

## 3. Management wants to pay coaches a monthly bonus based on your score. What could go wrong, and how would you protect against it?

This is the part I would push back on the most, because once a number becomes a target it stops measuring what we wanted (Goodhart's law). My score is built for *starting a conversation*, not for judging people, and it has not been validated against real churn.

What could go wrong:
- **Gaming.** A bonus for a low at-risk count means coaches may nudge members to check in just to scan the door tag, ask members to book and then no-show, or avoid taking on difficult members. Coaches can also quietly stop reporting or hide members who are already gone.
- **Unfair mix.** Coaches with many new members (no score), shift workers or members from a high-churn gym are judged on things they do not control. A coach with 40 members has a very noisy score compared to one with 80.
- **Perverse incentives.** A high score is a *reason to help*, but if it lowers the bonus, coaches have an incentive not to look at the risky members at all. Also, rewarding a low score punishes the coach who honestly saves a very risky member and the member is still not "green" yet.
- **Wrong target.** The business goal is keeping paying members and upgrades, not a low score. The score is a prediction and can be wrong in both directions.
- **Trust.** If coaches feel they are being graded by a black box, they will stop trusting the tool and the real value (early warning) is lost.

How I would protect against it:
1. **Pay on outcomes, not on the score:** retained members (still active after 90 days, for example) and upgrades, measured from billing data that coaches cannot influence. The score stays a coaching tool.
2. **If the score must be used, use improvement and not level**, and only on members who were flagged: "of the High-risk members, how many returned to normal activity and stayed?"
3. **Normalise and cap:** compare coaches against similar groups (same gym, similar member mix), require a minimum group size, and cap the bonus so one number cannot swing pay too far.
4. **Audit:** watch for suspicious patterns (check-ins without class use, bursts of visits right before month end, members reassigned between coaches).
5. **Validate first:** run the score for several months against real cancellations before it affects anyone's pay, and publish how it is calculated so coaches can see it is fair.
6. **Pilot with no money attached** for one quarter, then decide.
