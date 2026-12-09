import Mathlib.Analysis.Real.Sqrt
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Ring

namespace PenaltyMultiplicity
noncomputable section

def term (u : ℝ) := u - 4*u/(1+u^2)
def solves (u : ℝ) : Prop := ∀ z : ℝ, 0 ≤ term u*(z-u) + |z| - |u|

theorem positive_solution_of_polynomial (u : ℝ) (hu : 0 < u)
    (hp : u^3+u^2-3*u+1 = 0) : solves u := by
  have hn : 1 + u^2 ≠ 0 := ne_of_gt (by positivity)
  have h : term u = -1 := by
    unfold term
    field_simp
    nlinarith
  intro z
  rw [h, abs_of_pos hu]
  linarith [le_abs_self z]

theorem two_distinct_positive_solutions :
    ∃ u v : ℝ, 0 < u ∧ u < v ∧ solves u ∧ solves v := by
  have hs := Real.sq_sqrt (show 0 ≤ (2:ℝ) by norm_num)
  have hp := Real.sqrt_nonneg (2:ℝ)
  have hlo : 1 < Real.sqrt 2 := by nlinarith
  have hhi : Real.sqrt 2 < 2 := by nlinarith
  refine ⟨Real.sqrt 2 - 1, 1, by linarith, by linarith, ?_, ?_⟩
  · apply positive_solution_of_polynomial _ (by linarith)
    calc
      _ = (Real.sqrt 2 - 2)*((Real.sqrt 2)^2-2) := by ring
      _ = 0 := by rw [hs]; ring
  · exact positive_solution_of_polynomial 1 (by norm_num) (by norm_num)

#print axioms PenaltyMultiplicity.positive_solution_of_polynomial
#print axioms PenaltyMultiplicity.two_distinct_positive_solutions
end
end PenaltyMultiplicity

