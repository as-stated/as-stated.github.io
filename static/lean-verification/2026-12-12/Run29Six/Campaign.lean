import Mathlib.Data.Fintype.Fin
import Mathlib.Data.Finset.Basic

/- Finite six-point witness for the synchronous branch of Păcurar's
   Theorem 4.7(1). Points 0..2 are a₀..a₂ and 3..5 are b₀..b₂. -/
namespace Run29Six

def coord (x : Fin 6) : Nat :=
  if x.val % 3 = 2 then 3 else x.val % 3

def copy (x : Fin 6) : Nat := x.val / 3

def dist (x y : Fin 6) : Nat :=
  if copy x = copy y then (coord x - coord y) + (coord y - coord x) else 4

def f (x : Fin 6) : Fin 6 :=
  if x = 0 then 3 else if x = 1 then 4 else if x = 2 then 5 else
  if x = 3 then 0 else if x = 4 then 0 else 1

def g (x : Fin 6) : Fin 6 := f (f x)

def Y : Finset (Fin 6) := {0, 2}
def X1 : Finset (Fin 6) := Y
def X2 : Finset (Fin 6) := Y.image f
def X3 : Finset (Fin 6) := X2.image f
def X4 : Finset (Fin 6) := X3.image f

theorem distance_zero_iff : ∀ x y : Fin 6, dist x y = 0 ↔ x = y := by decide
theorem distance_symm : ∀ x y : Fin 6, dist x y = dist y x := by decide
theorem distance_triangle : ∀ x y z : Fin 6, dist x z ≤ dist x y + dist y z := by decide

theorem covering : ∀ x : Fin 6, x ∈ X1 ∨ x ∈ X2 ∨ x ∈ X3 ∨ x ∈ X4 := by decide
theorem first_return :
    ¬ (X2 ⊆ Y) ∧ ¬ (X3 ⊆ Y) ∧ ¬ (X4 ⊆ Y) ∧ ((X4.image f) ⊆ Y) := by decide

theorem cyclic_inclusions :
    (X1.image g) ⊆ X3 ∧ (X2.image g) ⊆ X4 ∧
    (X3.image g) ⊆ X1 ∧ (X4.image g) ⊆ X2 := by decide

theorem synchronous_half_contraction :
    ∀ x y : Fin 6,
      ((x ∈ X1 ∧ y ∈ X3) ∨ (x ∈ X2 ∧ y ∈ X4)) →
      2 * dist (g x) (g y) ≤ dist x y := by decide

theorem f_has_no_fixed_point : ∀ x : Fin 6, f x ≠ x := by decide
theorem g_has_two_fixed_points : g 0 = 0 ∧ g 3 = 3 ∧ (0 : Fin 6) ≠ 3 := by decide

#print axioms Run29Six.distance_zero_iff
#print axioms Run29Six.distance_symm
#print axioms Run29Six.distance_triangle
#print axioms Run29Six.covering
#print axioms Run29Six.first_return
#print axioms Run29Six.cyclic_inclusions
#print axioms Run29Six.synchronous_half_contraction
#print axioms Run29Six.f_has_no_fixed_point
#print axioms Run29Six.g_has_two_fixed_points

end Run29Six
