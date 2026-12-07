import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace BoundaryEquilibrium

noncomputable section

def flow (s e w i : ℝ) : ℝ × ℝ × ℝ × ℝ :=
  (1 - s - s*(4*e+w+i), s*(4*e+w+i) - 3*e, e-3*w, e-2*i)
def reproductionNumber : ℝ := 4/3 + 1/9 + 1/6

theorem full_nonnegative_domain_contains_a_distinct_stationary_state :
    reproductionNumber > 1 ∧
    flow 1 0 0 0 = (0,0,0,0) ∧
    flow (18/29) (11/87) (11/261) (11/174) = (0,0,0,0) ∧
    (0 : ℝ) ≤ 1 ∧ (0 : ℝ) < 18/29 ∧ (0 : ℝ) < 11/87 ∧
    (0 : ℝ) < 11/261 ∧ (0 : ℝ) < 11/174 ∧
    ¬ (∀ s e w i : ℝ, 0 ≤ s → 0 ≤ e → 0 ≤ w → 0 ≤ i →
      flow s e w i = (0,0,0,0) →
      (s,e,w,i) = (18/29, 11/87, 11/261,11/174)) := by
  refine ⟨by norm_num [reproductionNumber], by norm_num [flow], by norm_num [flow],
    by norm_num, by norm_num, by norm_num, by norm_num, by norm_num, ?_⟩
  intro h
  have hf := h 1 0 0 0 (by norm_num) (by norm_num) (by norm_num) (by norm_num)
    (by norm_num [flow])
  have he := congrArg Prod.fst hf
  norm_num at he

end

end BoundaryEquilibrium

#print axioms BoundaryEquilibrium.full_nonnegative_domain_contains_a_distinct_stationary_state
