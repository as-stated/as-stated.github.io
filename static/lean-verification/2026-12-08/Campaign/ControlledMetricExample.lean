import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace ControlledMetricExample

noncomputable section

def xi (x y z : ℝ) := x^2 + y^2 + z^2 - 1
def exampleP (x y t : ℝ) := Real.exp (-(x-y)^2 / t)
def exampleMap (x : ℝ) := if x = 1 then 1 else 0
def points : Set ℝ := {0, 1, 5}

theorem example_fails_codomain_and_contraction :
    (0 : ℝ) ∈ points ∧ (1 : ℝ) ∈ points ∧
    xi 0 0 0 < 1 ∧
    (∀ k t : ℝ, 0 < k → k < 1 → 0 < t →
      exampleP (exampleMap 0) (exampleMap 1) t < exampleP 0 1 (t / k)) := by
  refine ⟨by simp [points], by simp [points], by norm_num [xi], ?_⟩
  intro k t hk hkl ht
  unfold exampleP exampleMap
  norm_num
  rw [div_div_eq_mul_div]
  apply (div_lt_div_iff_of_pos_right ht).mpr
  linarith

end

end ControlledMetricExample

#print axioms ControlledMetricExample.example_fails_codomain_and_contraction



