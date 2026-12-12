module

import Mathlib.Analysis.Real.Sqrt
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring

/- Exact nullspace component of the two-sample full batch in
   Mulayoff--Michaeli (COLT 2024), Theorem 11(1), at the source-locked
   loss pair L₁(x,y)=x²/2+y⁴+y+1 and L₂(x,y)=x²/2+y⁴-y+1.
   This file certifies the projected-gradient premise and the cancellation
   in the full-batch linearized update. Source admissibility, Hessian
   nullspace and the theorem quantifier are reviewed separately. -/
namespace Run35FullBatch

def projectedGradientOne : ℝ := 1
def projectedGradientTwo : ℝ := -1
noncomputable def meanProjectedGradient : ℝ :=
  (projectedGradientOne + projectedGradientTwo) / 2

def individualSquareSum : ℝ :=
  projectedGradientOne ^ 2 + projectedGradientTwo ^ 2

noncomputable def step (eta y : ℝ) : ℝ := y - eta * meanProjectedGradient

noncomputable def iterate (eta : ℝ) : ℕ → ℝ
  | 0 => 1 / 10
  | n + 1 => step eta (iterate eta n)

theorem premise_positive : individualSquareSum = 2 := by
  norm_num [individualSquareSum, projectedGradientOne, projectedGradientTwo]
#print axioms Run35FullBatch.premise_positive

theorem full_batch_mean_zero : meanProjectedGradient = 0 := by
  norm_num [meanProjectedGradient, projectedGradientOne, projectedGradientTwo]
#print axioms Run35FullBatch.full_batch_mean_zero

theorem step_fixed (eta y : ℝ) : step eta y = y := by
  simp [step, full_batch_mean_zero]
#print axioms Run35FullBatch.step_fixed

theorem every_null_iterate_fixed (eta : ℝ) (n : ℕ) :
    iterate eta n = 1 / 10 := by
  induction n with
  | zero => rfl
  | succ n ih => simp [iterate, step_fixed, ih]
#print axioms Run35FullBatch.every_null_iterate_fixed

theorem null_square_bounded (eta : ℝ) (n : ℕ) :
    (iterate eta n) ^ 2 = 1 / 100 := by
  rw [every_null_iterate_fixed]
  norm_num
#print axioms Run35FullBatch.null_square_bounded

end Run35FullBatch


