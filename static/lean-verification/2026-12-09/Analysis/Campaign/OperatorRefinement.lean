import Mathlib.Analysis.Real.Sqrt
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Ring
import Mathlib.Tactic.Positivity

namespace OperatorRefinement

abbrev Mat := ℚ × ℚ × ℚ × ℚ

def mm (A B : Mat) : Mat :=
  (A.1*B.1+A.2.1*B.2.2.1, A.1*B.2.1+A.2.1*B.2.2.2,
   A.2.2.1*B.1+A.2.2.2*B.2.2.1, A.2.2.1*B.2.1+A.2.2.2*B.2.2.2)
def add (A B : Mat) : Mat :=
  (A.1+B.1, A.2.1+B.2.1, A.2.2.1+B.2.2.1, A.2.2.2+B.2.2.2)
def scale (q : ℚ) (A : Mat) : Mat := (q*A.1,q*A.2.1,q*A.2.2.1,q*A.2.2.2)
def fourth (A : Mat) := mm (mm A A) (mm A A)
def quad (A : Mat) (x y : ℚ) := x^2*A.1 + x*y*(A.2.1+A.2.2.1) + y^2*A.2.2.2
def trace (A : Mat) := A.1 + A.2.2.2
def det (A : Mat) := A.1*A.2.2.2-A.2.1*A.2.2.1
def path (t : ℚ) : Mat := (1+4*t,4*t,4*t,2+4*t)
def endpoints := scale (1/2) (add (fourth (path 0)) (fourth (path 1)))
def scaledIntegral :=
  scale (1/6) (add (scale 7 (fourth (path 0)))
    (add (scale 32 (fourth (path (1/4))))
      (add (scale 12 (fourth (path (1/2))))
        (add (scale 32 (fourth (path (3/4)))) (scale 7 (fourth (path 1)))))))

theorem midpoint_defect :
    quad endpoints 8 (-7) - quad (fourth (path (1/2))) 8 (-7) = -124 := by
  norm_num [quad,endpoints,scale,add,fourth,mm,path]

theorem integral_and_endpoint_invariants :
    (quad scaledIntegral 1 (-1), trace scaledIntegral, det scaledIntegral) =
      (595,29783,2757180) ∧
    (quad endpoints 1 (-1), trace endpoints, det endpoints) =
      (45,4137,25236) := by
  norm_num [scaledIntegral,quad,trace,det,endpoints,scale,add,fourth,mm,path]

theorem radical_quadratic_forms_reverse_order :
    (45+2*Real.sqrt 25236)/Real.sqrt (4137+2*Real.sqrt 25236) <
      (595+2*Real.sqrt 2757180)/Real.sqrt (15*(29783+2*Real.sqrt 2757180)) := by
  have hE := Real.sq_sqrt (show 0 ≤ (25236:ℝ) by norm_num)
  have hK := Real.sq_sqrt (show 0 ≤ (2757180:ℝ) by norm_num)
  have e0 := Real.sqrt_nonneg (25236:ℝ)
  have k0 := Real.sqrt_nonneg (2757180:ℝ)
  have e1 : 158 < Real.sqrt 25236 := by nlinarith
  have e2 : Real.sqrt 25236 < 159 := by nlinarith
  have k1 : 1660 < Real.sqrt 2757180 := by nlinarith
  have k2 : Real.sqrt 2757180 < 1661 := by nlinarith
  let dE := Real.sqrt (4137+2*Real.sqrt 25236)
  let dK := Real.sqrt (15*(29783+2*Real.sqrt 2757180))
  have sE : dE^2 = 4137+2*Real.sqrt 25236 := Real.sq_sqrt (by positivity)
  have sK : dK^2 = 15*(29783+2*Real.sqrt 2757180) := Real.sq_sqrt (by positivity)
  have pE : 0 < dE := Real.sqrt_pos.mpr (by positivity)
  have pK : 0 < dK := Real.sqrt_pos.mpr (by positivity)
  have bE : 66 < dE := by nlinarith
  have bK : dK < 705 := by nlinarith
  change (45+2*Real.sqrt 25236)/dE < (595+2*Real.sqrt 2757180)/dK
  calc
    _ < (11/2 : ℝ) := (div_lt_iff₀ pE).2 (by linarith)
    _ < _ := (lt_div_iff₀ pK).2 (by linarith)

#print axioms OperatorRefinement.midpoint_defect
#print axioms OperatorRefinement.integral_and_endpoint_invariants
#print axioms OperatorRefinement.radical_quadratic_forms_reverse_order
end OperatorRefinement


