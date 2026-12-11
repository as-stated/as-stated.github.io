module

import Mathlib.Analysis.Real.Sqrt
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring

/- Exact scalar specialization of Dong--Guo--Wu (2025), Theorem 2.1,
   printed equation (2.2), at A = 1, B = 2, p = 3, f = g = sqrt.
   The paper permits the one-dimensional complex Hilbert space. -/
namespace Run30Scalar

def dwSquaredScalar (t : ℝ) : ℝ := t ^ 2 + t ^ 4
def printedBeta : ℝ := 1 + (2 ^ 2) ^ 2
def printedRight : ℝ := 2 ^ (3 - 1) * 2 ^ (2 * 3) * printedBeta

theorem dw_squared_two : dwSquaredScalar 2 = 20 := by
  norm_num [dwSquaredScalar]
#print axioms Run30Scalar.dw_squared_two

theorem beta_is_seventeen : printedBeta = 17 := by
  norm_num [printedBeta]
#print axioms Run30Scalar.beta_is_seventeen

theorem sixth_power_of_dw_is_eight_thousand :
    (Real.sqrt (dwSquaredScalar 2)) ^ 6 = 8000 := by
  rw [dw_squared_two]
  calc
    (Real.sqrt (20 : ℝ)) ^ 6 = ((Real.sqrt (20 : ℝ)) ^ 2) ^ 3 := by ring
    _ = 20 ^ 3 := by rw [Real.sq_sqrt (by norm_num : (0 : ℝ) ≤ 20)]
    _ = 8000 := by norm_num
#print axioms Run30Scalar.sixth_power_of_dw_is_eight_thousand

theorem printed_right_is_four_thousand_three_hundred_fifty_two :
    printedRight = 4352 := by
  norm_num [printedRight, printedBeta]
#print axioms Run30Scalar.printed_right_is_four_thousand_three_hundred_fifty_two

theorem printed_inequality_fails :
    printedRight < (Real.sqrt (dwSquaredScalar 2)) ^ 6 := by
  rw [printed_right_is_four_thousand_three_hundred_fifty_two,
      sixth_power_of_dw_is_eight_thousand]
  norm_num
#print axioms Run30Scalar.printed_inequality_fails

end Run30Scalar
