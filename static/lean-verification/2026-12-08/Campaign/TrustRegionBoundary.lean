import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace TrustRegionBoundary

noncomputable section

def feasible (d₁ d₂ : ℝ) : Prop :=
  d₁ - d₂ = 0 ∧ 0 ≤ 1 + d₁ ∧ 0 ≤ 1 + d₂ ∧
    Real.sqrt (d₁^2 + d₂^2) ≤ Real.sqrt 2

def model (d₁ d₂ : ℝ) :=
  Real.exp (-1/4) * ((d₁+d₂)/2 + (d₁^2+d₂^2)/8)

theorem admissible_full_step_has_boundary_minimizer :
    (0 : ℝ) < 1 ∧ feasible (-1) (-1) ∧
    (∀ d₁ d₂, feasible d₁ d₂ → (d₁ ≠ -1 ∨ d₂ ≠ -1) →
      model (-1) (-1) < model d₁ d₂) ∧
    ¬ (0 < (1 : ℝ) + (-1) ∧ 0 < (1 : ℝ) + (-1)) := by
  refine ⟨by norm_num, by norm_num [feasible], ?_, by norm_num⟩
  intro d₁ d₂ hf hd
  have heq : d₂ = d₁ := by linarith [hf.1]
  subst d₂
  have hne : d₁ ≠ -1 := hd.elim id id
  have hl : -1 < d₁ := lt_of_le_of_ne (by linarith [hf.2.1]) (Ne.symm hne)
  unfold model
  apply mul_lt_mul_of_pos_left _ (Real.exp_pos _)
  nlinarith [mul_pos (show 0 < d₁ + 1 by linarith) (show 0 < d₁ + 3 by linarith)]

end

end TrustRegionBoundary

#print axioms TrustRegionBoundary.admissible_full_step_has_boundary_minimizer


