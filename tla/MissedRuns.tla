---------------------------- MODULE MissedRuns ----------------------------
(***************************************************************************)
(* A unified, parameterised model of how periodic job schedulers treat    *)
(* (a) scheduled times that pass while the scheduler is unavailable and   *)
(* (b) scheduled times that arrive while an earlier run is still active.  *)
(*                                                                         *)
(* Each real scheduler configuration is an instance of three constants:   *)
(*   CATCH   in {"None","Latest","All"}   what happens to missed times     *)
(*   OVERLAP in {"Allow","Skip","BufOneFirst","BufOneLatest","BufAll",    *)
(*               "BufAllLIFO","BufAllAged","Replace"}  on overlap        *)
(*   W       starting deadline in ticks (INF = no deadline)                *)
(* The mapping from products to constants is derived from their source    *)
(* code and documentation (see paper, Table 2).                            *)
(***************************************************************************)
EXTENDS Integers, Sequences, FiniteSets

CONSTANTS H,        \* horizon in ticks
          P,        \* schedule period in ticks (nominal times are multiples of P)
          D,        \* maximum job duration in ticks (actual duration 1..D)
          OD,       \* outage budget: total ticks the scheduler may be down
          W,        \* starting deadline in ticks
          INF,      \* a number larger than H, used for "no deadline"
          CATCH, OVERLAP,
          L,        \* lateness bound used by property BoundedLateness
          AGE       \* age threshold of the age-bounded newest-first policy (ticks)

Nom == {t \in 1..H : t % P = 0}

VARIABLES now, down, lastProc, buf, run, status, startAt, stale
vars == <<now, down, lastProc, buf, run, status, startAt, stale>>

Range(s) == {s[i] : i \in DOMAIN s}
Last(s)  == s[Len(s)]

RECURSIVE SortSeq(_)
SortSeq(S) == IF S = {} THEN << >>
              ELSE LET m == CHOOSE x \in S : \A y \in S : x <= y
                   IN  <<m>> \o SortSeq(S \ {m})

Init == /\ now = 0
        /\ down = 0
        /\ lastProc = 0
        /\ buf = << >>
        /\ run = {}
        /\ status = [t \in Nom |-> "wait"]
        /\ startAt = [t \in Nom |-> -1]
        /\ stale = FALSE

(* A running job finishes after at least one tick. *)
Finish == \E r \in run : /\ now > r.s
                         /\ run' = run \ {r}
                         /\ UNCHANGED <<now, down, lastProc, buf, status, startAt, stale>>

(* Overlap decision: given the ordered candidate queue Q and whether a    *)
(* run is active, return which times start, which stay buffered, and      *)
(* whether the active run is terminated.                                  *)
Decide(Q, busy, tick) ==
  LET n == Len(Q) IN
  CASE OVERLAP = "Allow" ->
         [start |-> Range(Q), keep |-> << >>, kill |-> FALSE]
    [] OVERLAP = "Skip" ->
         [start |-> IF ~busy /\ n > 0 THEN {Head(Q)} ELSE {},
          keep  |-> << >>, kill |-> FALSE]
    [] OVERLAP = "BufOneFirst" ->       \* keep the oldest waiting time
         IF n = 0 THEN [start |-> {}, keep |-> << >>, kill |-> FALSE]
         ELSE IF ~busy
              THEN [start |-> {Head(Q)},
                    keep  |-> IF n > 1 THEN <<Q[2]>> ELSE << >>, kill |-> FALSE]
              ELSE [start |-> {}, keep |-> <<Head(Q)>>, kill |-> FALSE]
    [] OVERLAP = "BufOneLatest" ->      \* keep only the newest waiting time
         IF n = 0 THEN [start |-> {}, keep |-> << >>, kill |-> FALSE]
         ELSE IF ~busy
              THEN [start |-> {Last(Q)}, keep |-> << >>, kill |-> FALSE]
              ELSE [start |-> {}, keep |-> <<Last(Q)>>, kill |-> FALSE]
    [] OVERLAP = "BufAll" ->
         IF n = 0 THEN [start |-> {}, keep |-> << >>, kill |-> FALSE]
         ELSE IF ~busy
              THEN [start |-> {Head(Q)}, keep |-> Tail(Q), kill |-> FALSE]
              ELSE [start |-> {}, keep |-> Q, kill |-> FALSE]
    [] OVERLAP = "BufAllLIFO" ->      \* hypothetical: queue all, newest first
         IF n = 0 THEN [start |-> {}, keep |-> << >>, kill |-> FALSE]
         ELSE IF ~busy
              THEN [start |-> {Last(Q)}, keep |-> SubSeq(Q, 1, n - 1), kill |-> FALSE]
              ELSE [start |-> {}, keep |-> Q, kill |-> FALSE]
    [] OVERLAP = "BufAllAged" ->      \* proposed AB-NFB: newest first, but oldest first
                                      \* once the oldest waiting time is AGE ticks old
         IF n = 0 THEN [start |-> {}, keep |-> << >>, kill |-> FALSE]
         ELSE IF busy THEN [start |-> {}, keep |-> Q, kill |-> FALSE]
         ELSE IF tick - Head(Q) >= AGE
              THEN [start |-> {Head(Q)}, keep |-> Tail(Q), kill |-> FALSE]
              ELSE [start |-> {Last(Q)}, keep |-> SubSeq(Q, 1, n - 1), kill |-> FALSE]
    [] OVERLAP = "Replace" ->
         IF n = 0 THEN [start |-> {}, keep |-> << >>, kill |-> FALSE]
         ELSE [start |-> {Last(Q)}, keep |-> << >>, kill |-> busy]

(* One tick passes. If up, the scheduler processes all nominal times      *)
(* that became due since it last ran.                                     *)
Tick(up) ==
  /\ now < H
  /\ \A r \in run : now + 1 - r.s <= D       \* jobs finish within D ticks
  /\ up \/ down < OD
  /\ now' = now + 1
  /\ down' = IF up THEN down ELSE down + 1
  /\ IF ~up
     THEN UNCHANGED <<lastProc, buf, run, status, startAt, stale>>
     ELSE
       LET n   == now + 1
           U   == {t \in Nom : lastProc < t /\ t <= n}
           C0  == CASE CATCH = "None"   -> {t \in U : t = n}
                    [] CATCH = "Latest" -> IF U = {} THEN {}
                                           ELSE {CHOOSE t \in U : \A y \in U : y <= t}
                    [] CATCH = "All"    -> U
           Q0  == buf \o SortSeq(C0)
           Q   == SelectSeq(Q0, LAMBDA t : n - t <= W)
           dec == Decide(Q, run # {}, n)
           dropped == (U \ C0) \cup (Range(Q0) \ (dec.start \cup Range(dec.keep)))
           killed  == IF dec.kill THEN {r.t : r \in run} ELSE {}
       IN
       /\ lastProc' = n
       /\ buf' = dec.keep
       /\ run' = (IF dec.kill THEN {} ELSE run) \cup {[t |-> x, s |-> n] : x \in dec.start}
       /\ status' = [t \in Nom |-> IF t \in dec.start THEN "start"
                                  ELSE IF t \in dropped THEN "drop"
                                  ELSE IF t \in killed  THEN "kill"
                                  ELSE status[t]]
       /\ startAt' = [t \in Nom |-> IF t \in dec.start THEN n ELSE startAt[t]]
       /\ stale' = (stale \/ \E x \in dec.start :
                               \E y \in (U \cup Range(buf)) \ dec.start : y > x)

Next == Finish \/ Tick(TRUE) \/ Tick(FALSE)
Spec == Init /\ [][Next]_vars

(*************************** Properties ***********************************)
TypeOK == /\ now \in 0..H
          /\ status \in [Nom -> {"wait","start","drop","kill"}]

NoOverlap       == Cardinality(run) <= 1                 \* never two runs at once
NoLoss          == \A t \in Nom : status[t] # "drop"     \* no scheduled time silently dropped
NoKill          == \A t \in Nom : status[t] # "kill"     \* no started run terminated
BoundedLateness == \A t \in Nom : status[t] = "start" => startAt[t] - t <= L
Freshness       == ~stale                                \* never run an older time while a newer one is due
BufferBounded   == Len(buf) <= 1
=============================================================================
