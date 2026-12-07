import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Topology.Order.IntermediateValue

namespace InvariantBoundary

noncomputable section

def incidence (s i : ℝ) := 40*Real.exp (-i)*s*i
def stationary (s v e q i r : ℝ) : Prop :=
  1 - incidence s i - 2*s + v+q=0 ∧
  s-3*v=0 ∧ incidence s i-4*e=0 ∧ e-3*q=0 ∧
  e+q-4*i=0 ∧ v+e+i-r=0

def inRegion (s v e q i r : ℝ) :=
  0 ≤ s ∧ 0 ≤ v ∧ 0 ≤ e ∧ 0 ≤ q ∧ 0 ≤ i ∧ 0 ≤ r ∧ s+v+e+q+i+r ≤ 1

def crossing (e : ℝ) := (3-11*e)/5 - (3/10)*Real.exp (e/3)

theorem disease_free_and_endemic_equilibria_share_the_printed_region :
    (2 : ℝ) > 1 ∧
    stationary (3/5) (1/5) 0 0 0 (1/5) ∧ inRegion (3/5) (1/5) 0 0 0 (1/5) ∧
    ∃ s v e q i r : ℝ, 0 < e ∧ 0 < i ∧
      stationary s v e q i r ∧ inRegion s v e q i r := by
  refine ⟨by norm_num,by norm_num [stationary,incidence],by norm_num [inRegion],?_⟩
  have ch : Continuous crossing := by unfold crossing; fun_prop
  have hright : crossing (3/11) < 0 := by
    unfold crossing
    rw [show ((3-11*(3/11))/5 : ℝ) = 0 by norm_num]
    linarith [Real.exp_pos ((3/11:ℝ)/3)]
  have hleft : 0 < crossing 0 := by norm_num [crossing]
  have hc := intermediate_value_Icc' (show (0:ℝ) ≤ 3/11 by norm_num) ch.continuousOn
  obtain ⟨e,he,hz⟩ := hc (show (0:ℝ) ∈ Set.Icc (crossing (3/11)) (crossing 0) from
    ⟨le_of_lt hright,le_of_lt hleft⟩)
  have he0 : 0 < e := by
    rcases lt_or_eq_of_le he.1 with h | h
    · exact h
    · subst e
      linarith
  have hsEq : (3-11*e)/5 = (3/10)*Real.exp (e/3) := by unfold crossing at hz; linarith
  let s := (3-11*e)/5
  have hs : 0 < s := by rw [show s = (3/10)*Real.exp (e/3) from hsEq]; positivity
  have hIn : incidence s (e/3) = 4*e := by
    unfold incidence
    rw [show s = (3/10)*Real.exp (e/3) from hsEq, Real.exp_neg]
    have he' : Real.exp (e/3) ≠ 0 := (Real.exp_pos _).ne'
    field_simp [he']; ring
  refine ⟨s,s/3,e,e/3,e/3,(s+4*e)/3,he0,by positivity,?_,?_⟩
  · unfold stationary
    rw [hIn]
    dsimp [s]
    refine ⟨?_,?_,?_,?_,?_,?_⟩ <;> linarith
  · refine ⟨hs.le,by positivity,he0.le,by positivity,by positivity,by positivity,?_⟩
    dsimp [s]
    linarith

end

end InvariantBoundary

#print axioms InvariantBoundary.disease_free_and_endemic_equilibria_share_the_printed_region
