import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace CooperativeAverage

noncomputable section

def received : List ℝ := [0, 0, 0, 1/2]
def center (values : List ℝ) : ℝ := values.sum / values.length
def retained (values : List ℝ) (threshold : ℝ) : List ℝ :=
  values.filter (fun datum => decide (|datum - center values| ≤ threshold))

theorem equal_weight_update_exits_cooperative_interval :
    retained received 1 = received ∧
    retained (0 :: received) 1 = 0 :: received ∧
    0 < center (0 :: retained received 1) ∧
    center (0 :: retained received 1) ∉ Set.Icc (0 : ℝ) 0 := by
  have h : retained received 1 = received := by
    norm_num [retained, received, center, List.filter_cons, abs_of_nonneg, abs_of_nonpos, abs_le]
  refine ⟨h, ?_, ?_, ?_⟩
  · norm_num [retained, received, center, List.filter_cons, abs_of_nonneg, abs_of_nonpos, abs_le]
  · rw [h]
    norm_num [center, received]
  · rw [h]
    norm_num [center, received, Set.mem_Icc]

end

end CooperativeAverage

#print axioms CooperativeAverage.equal_weight_update_exits_cooperative_interval


