# Source-to-Lean fidelity for Run 06

The final PMLR source is SHA-256 `312cb56c9c479dfb3ebd3a921a6887917ed6421e77343d4daf4af8960eb151cb`. Equation (1), PDF p. 4, defines joint non-bootstrapped actions by factor thresholds. In the two-agent binary witness, the baseline observes only joint action `(0,0)` at the initial state, with `m>0` observations and threshold `m`; each factor's action 1 count is zero. Therefore only `(0,0)` is jointly feasible. Lean's `feasible false false` and its negation on the other three actions encode this resulting finite set.

Algorithms 3 and 8 line 2 and the accompanying prose quantify over **every** joint completion of each local action. Lean's `printedDomainOne` and `printedDomainTwo` use exactly this universal quantifier over `Bool`. It proves each printed local domain empty despite the feasible joint action. Algorithm 2's branch selection and the exact factorized MDP are checked mathematically outside this Lean file; the released implementation uses a different mask.

Appendix K p. 21 describes a stricter convention requiring identical next-state laws to share an identifier. The witness may use `D_i=(i,x_i∨a_i)` under that convention. At the initial state this has exactly the same counts as the local-action identifier in the technical note, so the finite Lean result and the source counterexample are unchanged. No generalization to all factored MDPs is formalized.

A separate GPT-6.2-Sol Extra High *requested* advisory review inspected the final source and Lean file and corroborated this narrow correspondence. Effective model and effort metadata were unavailable. This is not human verification. The four Lean theorems have no axiom dependencies.
