import Mathlib.Tactic.FinCases
import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace NullTargetCell

noncomputable section

def outer (a b c d : ℝ) : Prop :=
  0 ≤ a ∧ 0 ≤ b ∧ 0 ≤ c ∧ 0 ≤ d ∧
  a+b=1/2 ∧ c+d=1/2 ∧ a+c=1/2 ∧ b+d=1/2
def unit (x : ℝ) := x ∈ Set.Icc (0 : ℝ) 1
def compatible (a b c d A B C D : ℝ) : Prop :=
  outer a b c d ∧ unit A ∧ unit B ∧ unit C ∧ unit D ∧
  a*A+b*B+c*C+d*D=0
def pooled (mass weighted theta : ℝ) : Prop := unit theta ∧ mass*theta=weighted

lemma positive_target_is_zero {a b c d A B C D theta : ℝ}
    (h : compatible a b c d A B C D) (hd : 0 < d)
    (target : pooled (d/2) (d*D/2) theta) : theta = 0 := by
  rcases h with ⟨⟨ha,hb,hc,_,_,_,_,_⟩,hA,hB,hC,hD,zero⟩
  have ha' := mul_nonneg ha hA.1
  have hb' := mul_nonneg hb hB.1
  have hc' := mul_nonneg hc hC.1
  have hD0 := mul_nonneg (le_of_lt hd) hD.1
  have hz : d*D=0 := by linarith
  rcases mul_eq_zero.mp hz with bad|hD
  · linarith
  · have h := target.2
    rw [hD] at h
    rcases mul_eq_zero.mp (show d/2*theta=0 by linarith) with bad|goal
    · linarith
    · exact goal

theorem null_cell_program_strictly_enlarges_the_sharp_set :
    compatible (1/4) (1/4) (1/4) (1/4) 0 0 0 0 ∧
    pooled (1/8) 0 0 ∧
    compatible 0 (1/2) (1/2) 0 0 0 0 0 ∧
    pooled 0 0 1 ∧
    (∀ a b c d A B C D theta : ℝ,
      compatible a b c d A B C D → 0 < d → pooled (d/2) (d*D/2) theta → theta = 0) := by
  refine ⟨?_,?_,?_,?_,fun _ _ _ _ _ _ _ _ _ => positive_target_is_zero⟩ <;>
    norm_num [compatible,outer,pooled,unit,Set.mem_Icc]

def group2 (j : Fin 4) : ℝ := if j.val < 2 then 1/2 else 0
def group1null (j : Fin 4) : ℝ := if j.val = 1 ∨ j.val = 2 then 1/2 else 0
def cellMean (target : ℝ) (j : Fin 4) : ℝ :=
  if j.val=0 then 1/2 else if j.val=1 then 1/4 else if j.val=2 then 0 else target
def pooledMass (a b : ℝ) := a/2+b/2
def pooledMoment (a b firstMean secondMean : ℝ) := a*firstMean/2+b*secondMean/2

theorem whole_program_feasible_for_every_null_cell_value :
    (∀ j, 0 ≤ group2 j) ∧ group2 0 + group2 1 + group2 2 + group2 3 = 1 ∧
    group2 2 + group2 3 = 0 ∧ group2 1 + group2 3 = 1/2 ∧
    (group2 0 + group2 1 + group2 2 + group2 3)*(1/2) = 1/2 ∧
    (∀ j, 0 < pooledMass (1/4) (group2 j)) ∧
    ∀ target : ℝ, unit target → ∀ j,
      pooled (pooledMass (group1null j) (group2 j))
        (pooledMoment (group1null j) (group2 j) 0 (1/2)) (cellMean target j) := by
  refine ⟨?_,by norm_num [group2],by norm_num [group2],by norm_num [group2],
    by norm_num [group2],?_,?_⟩
  · intro j
    fin_cases j <;> norm_num [group2]
  · intro j
    fin_cases j <;> norm_num [pooledMass,group2]
  · intro target ht j
    fin_cases j <;> norm_num [pooled,pooledMass,pooledMoment,group1null,group2,cellMean,unit,Set.mem_Icc] at *
    exact ht

end

end NullTargetCell

#print axioms NullTargetCell.positive_target_is_zero
#print axioms NullTargetCell.null_cell_program_strictly_enlarges_the_sharp_set

#print axioms NullTargetCell.whole_program_feasible_for_every_null_cell_value
