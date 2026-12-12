import Lean

/-!
Run 45, Cohn--Rajagopal, the local L5 symmetry description after Theorem 2.1.
The source's upper-layer coordinates are scaled by two to integers. Their
fifth coordinate is therefore two, and odd half-sign parity is equivalent
to product of the first four scaled coordinates equal to minus one.
This checks one published upper-layer point and its image under a signed
coordinate permutation fixing coordinate five. The complete symmetry group
classification is outside this formal certificate.
-/

namespace Run45Symmetry

abbrev ScaledVec := Fin 5 → Int

def point : ScaledVec := fun i =>
  if i = 0 then -1 else if i = 4 then 2 else 1

def flipFirst (x : ScaledVec) : ScaledVec :=
  fun i => if i = 0 then -x i else x i

def topParity (x : ScaledVec) : Prop :=
  x 4 = 2 ∧ x 0 * x 1 * x 2 * x 3 = -1

theorem published_point_in_upper_parity : topParity point := by
  simp [topParity, point]

theorem signed_map_fixes_fifth (x : ScaledVec) : flipFirst x 4 = x 4 := by
  simp [flipFirst]

theorem flipped_point_outside_upper_parity : ¬ topParity (flipFirst point) := by
  simp [topParity, flipFirst, point]

theorem printed_coordinate_action_fails :
    topParity point ∧ flipFirst point 4 = point 4 ∧
    ¬ topParity (flipFirst point) := by
  exact ⟨published_point_in_upper_parity, signed_map_fixes_fifth point,
    flipped_point_outside_upper_parity⟩

#print axioms published_point_in_upper_parity
#print axioms signed_map_fixes_fifth
#print axioms flipped_point_outside_upper_parity
#print axioms printed_coordinate_action_fails

end Run45Symmetry
