import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace AveragedReflection

noncomputable section

def reflection (x : ℝ) := -x
def averaged (rho x : ℝ) := (1 - rho) * x + rho * reflection x

theorem nonexpansive_reflection_fails_firm_nonexpansiveness :
    (∀ x y : ℝ, |reflection x - reflection y| ≤ |x - y|) ∧
    (∀ x : ℝ, |averaged (3/4) x| = |x| / 2) ∧
    ∃ rho : ℝ, 0 < rho ∧ rho < 1 ∧
      ¬ (∀ x y : ℝ, (averaged rho x - averaged rho y)^2 ≤
          (averaged rho x - averaged rho y) * (x-y)) := by
  constructor
  · intro x y
    rw [show reflection x - reflection y = -(x - y) by unfold reflection; ring, abs_neg]
  · constructor
    · intro x
      rw [show averaged (3/4) x = -(1/2)*x by unfold averaged reflection; ring, abs_mul]
      norm_num; ring
    · refine ⟨3/4, by norm_num, by norm_num, ?_⟩
      intro h
      have bad := h 1 0
      norm_num [averaged, reflection] at bad

end

end AveragedReflection

#print axioms AveragedReflection.nonexpansive_reflection_fails_firm_nonexpansiveness


