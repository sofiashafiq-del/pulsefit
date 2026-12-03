# PulseFit Member Retention Tracker: Product Spec

Status: v1 (assumptions are marked **A#**, open questions are in section 6)

## 1. Users and problems

| User | Problem today | What they need from v1 |
|---|---|---|
| **Coach** (40-80 members, on a phone between sessions) | Cannot tell who is drifting. Members leave quietly, so the coach hears about it at cancellation. | A short list, worst first, with a plain reason and a suggested action. Readable in under 10 seconds on a phone. |
| **Gym manager / management** | Churn is only visible after the fact. They want to reward retention and upgrades. | Run the calculation, see the overall picture, trust that the number is fair. (Dashboard is out of scope for v1, see section 5.) |
| **Member** (indirect) | Gets ignored until they leave. | A timely, human check-in from their coach. |

Main flow: the system finds drifting members early, the coach has a conversation, and the member stays.

## 2. Definitions

**At risk** = a member whose recent behaviour has dropped clearly below their *own* normal behaviour. We compare each member to themselves, not to other members (A1), which is also fairer to members with irregular schedules.

**Windows (A2).** Recent window = last 28 days. Baseline = the 56 days before that, converted to a 28-day rate. Recomputed daily.

**Score** = 0 to 100, the sum of four signals. Every signal that adds points also stores a human-readable reason.

| Signal | Max | Rule |
|---|---|---|
| Visit drop | 40 | Drop % = 1 - recent visits / baseline rate. 0 points at 10% drop or less, rising linearly to 40 points at 70% or more. |
| Time since last visit, relative to the member's own rhythm | 25 | ratio = days since last visit / member's median gap between visits (min 2 days). 0 points at ratio 1.5 or less, 25 points at ratio 4 or more. A shift worker who always has 5-day gaps is not penalised for a 5-day gap. |
| Class variety lost | 20 | 10 points for each class type attended in the baseline but not in the recent window (max 20). Needs at least 2 types in baseline. |
| Booking reliability | 15 | Cancelled plus no-show share of recent bookings, counted only with at least 3 bookings. 0 points at 25% or less, 15 points at 75% or more. |

**Levels (A3):** High 60 or more, Medium 30 to 59, Low under 30.

**New members (A4).** Members with fewer than 42 days since joining do not have enough history. Their level is "New" and no score is computed. Exception: if a new member has not visited at all in 14 days, they are flagged for an onboarding check-in.

**Upgrade hint (A5).** Low-risk Basic or Plus members who visit 12 or more times in 28 days get an "upgrade candidate" note. This is a conversation prompt, not part of the risk score.

**Suggested action** is chosen by rule from the strongest reason, for example lost class variety leads to "Invite them to try their old class this week."

## 3. Data model

```
Gym 1---* Member (home gym)      Gym 1---* Visit      Gym 1---* ClassBooking
Coach 1---* Member               Plan 1---* Member
Member 1---* Visit               Member 1---* ClassBooking
Member 1---* RiskScore           (one row per member per calculation day)
```

- **Gym**(id, name)
- **Coach**(id, name, gym_id, api_token)
- **Plan**(id, name, monthly_price): Basic, Plus, Premium
- **Member**(id, name, coach_id, plan_id, home_gym_id, joined_on, status active or cancelled)
- **Visit**(id, member_id, gym_id, checked_in_at)
- **ClassBooking**(id, member_id, gym_id, class_type, class_at, status booked, attended, cancelled or no_show)
- **RiskScore**(id, member_id, calculated_on, score, level, reasons JSON, metrics JSON, suggested_action)

History is kept in RiskScore so the trend can be shown and so a score can be explained later. Re-running on the same day replaces that day's row.

## 4. Screens and flows

```
My Members (phone)                  Member detail
+------------------------+          +------------------------+
| My Members   (52)      |          | < Back                 |
| [High 7][Med 12][All]  |          | Ali Khan   HIGH 78     |
|------------------------|          | Plus, Gym 2, 14 mo     |
| Ali Khan        HIGH 78|  --tap-> | Why                    |
| visits -60%, stopped   |          |  - visits down 60%     |
| spin and strength      |          |  - stopped spin, ...   |
|------------------------|          | Visits per week  (bar) |
| Sara Noor       MED 41 |          | Classes: before/now    |
| 12 days since visit    |          | Next action: call him  |
+------------------------+          +------------------------+
```

Flow: the coach opens the list, taps the top member, reads the reasons, calls or messages the member. A manager can trigger recalculation by hand (API in v1).

## 5. Edge cases and scope

**Handled:** new members; members with too little history to compare against (fewer than 4 visits in the baseline window) are scored Low with a note and never cause a divide-by-zero; cancelled members (excluded); members with zero bookings; irregular schedules (own-rhythm comparison); a coach seeing only their own members, enforced on the server; the same-day re-run (idempotent).

**Known risks, not solved in v1:**
- Seasonality such as January, holidays and Ramadan changes everyone's pattern (see Part 3).
- Injury, travel or a paused membership looks like drifting.
- Multi-gym members: visits to non-home gyms are counted (all gyms).
- Gaming if the score is tied to pay (see Part 3).
- Score is rule-based and not validated against real churn data.

**Out of scope:** real login and sessions (simple per-coach token instead), management dashboard, notifications, editing or logging coach follow-ups, payments, deployment, visual polish.

## 6. Open questions for the business

1. What counts as "kept" for a bonus: still a member after 3 months? 12? Who owns members who change coach?
2. Do members pause or freeze memberships? Should those be excluded?
3. Is there past cancellation data so we can check which signals really predict churn?
4. What do coaches actually do after seeing a flag, and may they message members from the app?
5. Is the bonus really tied to the score, or to actual retention? (Strongly prefer actual retention.)
6. Do members use several gyms, and how are visits logged for them?
7. Are there seasonal patterns we should adjust for (January, summer, Ramadan)?
8. What data privacy rules apply to health-adjacent behaviour data and to who can see it?
