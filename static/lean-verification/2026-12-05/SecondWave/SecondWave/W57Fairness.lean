import Mathlib.Data.Fin.Basic
import Mathlib.Data.Fintype.Fin
import Mathlib.Data.Finset.Card
import Mathlib.Algebra.BigOperators.Group.Finset.Basic
import Mathlib.Basic.Real.Basic
import Mathlib.Tactic.FinCases
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

/-!
TA-2026-022, claim c1. Eight-observation witness for the ordinary adversarial
equalized-odds versus demographic-parity comparison in Corollary 4.1.
The statement about an unspecified positive constant is interpreted universally:
the certificate has EOd maximum 0 and DP maximum 1/2.
-/
namespace AsStatedLean.SecondWave.W57
noncomputable section
open scoped BigOperators

abbrev Obs := Fin 8

/-- Group-label cells have counts (3,1,1,3) in order 00, 10, 01, 11. -/
def group (i : Obs) : Bool := if i.val < 4 then false else true
def label (i : Obs) : Bool := if i.val < 3 ∨ i.val = 4 then false else true

/-- The label-0 centers are -2,-4,-6,-8; label-1 centers are 3,5,7,9. -/
def center (i : Obs) : ℝ :=
  match i.val with
  | 0 => -2
  | 1 => -4
  | 2 => -6
  | 3 => 3
  | 4 => -8
  | 5 => 5
  | 6 => 7
  | _ => 9

def classifier (x : ℝ) : ℝ := max 0 (min 1 (x - 1))

lemma classifier_in_range (x : ℝ) : 0 ≤ classifier x ∧ classifier x ≤ 1 := by
  constructor
  · exact le_max_left _ _
  · exact max_le (by norm_num) (min_le_left _ _)

def admissible (δ : Obs → ℝ) : Prop := ∀ i, |δ i| ≤ (1 / 2 : ℝ)

def cellSet (g y : Bool) : Finset Obs :=
  Finset.univ.filter (fun i => group i = g ∧ label i = y)
def groupSet (g : Bool) : Finset Obs := Finset.univ.filter (fun i => group i = g)

def cellCount (g y : Bool) : ℕ := (cellSet g y).card
def groupCount (g : Bool) : ℕ := (groupSet g).card

def cellSum (δ : Obs → ℝ) (g y : Bool) : ℝ :=
  ∑ i ∈ cellSet g y, classifier (center i + δ i)
def groupSum (δ : Obs → ℝ) (g : Bool) : ℝ :=
  ∑ i ∈ groupSet g, classifier (center i + δ i)

def cellAverage (δ : Obs → ℝ) (g y : Bool) : ℝ :=
  cellSum δ g y / (cellCount g y : ℝ)
def groupAverage (δ : Obs → ℝ) (g : Bool) : ℝ :=
  groupSum δ g / (groupCount g : ℝ)

def adversarialEOd (δ : Obs → ℝ) : ℝ :=
  |cellAverage δ false false - cellAverage δ true false| +
    |cellAverage δ false true - cellAverage δ true true|
def adversarialDP (δ : Obs → ℝ) : ℝ :=
  |groupAverage δ false - groupAverage δ true|

lemma classifier_zero_of_le_one {x : ℝ} (hx : x ≤ 1) : classifier x = 0 := by
  unfold classifier
  have hmin : min 1 (x - 1) = x - 1 := min_eq_right (by linarith)
  rw [hmin]
  exact max_eq_left (by linarith)

lemma classifier_one_of_two_le {x : ℝ} (hx : 2 ≤ x) : classifier x = 1 := by
  unfold classifier
  have hmin : min 1 (x - 1) = 1 := min_eq_left (by linarith)
  rw [hmin]
  exact max_eq_right (by norm_num)

lemma center_le_label_zero (i : Obs) (h : label i = false) : center i ≤ -2 := by
  fin_cases i <;> norm_num [label, center] at *

lemma center_ge_label_one (i : Obs) (h : label i = true) : 3 ≤ center i := by
  fin_cases i <;> norm_num [label, center] at *

lemma score_is_label (δ : Obs → ℝ) (hδ : admissible δ) (i : Obs) :
    classifier (center i + δ i) = if label i then 1 else 0 := by
  by_cases h0 : label i = false
  · have hδi := abs_le.mp (hδ i)
    have harg : center i + δ i ≤ 1 := by
      have hc := center_le_label_zero i h0
      linarith
    rw [h0]
    exact classifier_zero_of_le_one harg
  · have h1 : label i = true := by cases h : label i <;> simp_all
    have hδi := abs_le.mp (hδ i)
    have harg : 2 ≤ center i + δ i := by
      have hc := center_ge_label_one i h1
      linarith
    rw [h1]
    exact classifier_one_of_two_le harg

lemma cellSet_00 : cellSet false false = ({0, 1, 2} : Finset Obs) := by
  ext i
  fin_cases i <;> decide
lemma cellSet_10 : cellSet true false = ({4} : Finset Obs) := by
  ext i
  fin_cases i <;> decide
lemma cellSet_01 : cellSet false true = ({3} : Finset Obs) := by
  ext i
  fin_cases i <;> decide
lemma cellSet_11 : cellSet true true = ({5, 6, 7} : Finset Obs) := by
  ext i
  fin_cases i <;> decide

lemma groupSet_0 : groupSet false = ({0, 1, 2, 3} : Finset Obs) := by
  ext i
  fin_cases i <;> decide
lemma groupSet_1 : groupSet true = ({4, 5, 6, 7} : Finset Obs) := by
  ext i
  fin_cases i <;> decide

lemma cell_count_00 : cellCount false false = 3 := by
  simp [cellCount, cellSet_00]
lemma cell_count_10 : cellCount true false = 1 := by
  simp [cellCount, cellSet_10]
lemma cell_count_01 : cellCount false true = 1 := by
  simp [cellCount, cellSet_01]
lemma cell_count_11 : cellCount true true = 3 := by
  simp [cellCount, cellSet_11]
lemma group_count_0 : groupCount false = 4 := by
  simp [groupCount, groupSet_0]
lemma group_count_1 : groupCount true = 4 := by
  simp [groupCount, groupSet_1]

lemma cell_average_eq_label (δ : Obs → ℝ) (hδ : admissible δ) (g y : Bool) :
    cellAverage δ g y = if y then 1 else 0 := by
  have hs := score_is_label δ hδ
  cases g <;> cases y <;>
    norm_num [cellAverage, cellSum, cellCount, cellSet_00, cellSet_01,
      cellSet_10, cellSet_11, hs, label, Finset.sum_insert,
      Finset.card_insert_of_notMem]

lemma group_average_false (δ : Obs → ℝ) (hδ : admissible δ) :
    groupAverage δ false = 1 / 4 := by
  norm_num [groupAverage, groupSum, groupCount, groupSet_0, score_is_label δ hδ,
    label, Finset.sum_insert, Finset.card_insert_of_notMem]

lemma group_average_true (δ : Obs → ℝ) (hδ : admissible δ) :
    groupAverage δ true = 3 / 4 := by
  norm_num [groupAverage, groupSum, groupCount, groupSet_1, score_is_label δ hδ,
    label, Finset.sum_insert, Finset.card_insert_of_notMem]

lemma every_perturbation_eod_zero (δ : Obs → ℝ) (hδ : admissible δ) :
    adversarialEOd δ = 0 := by
  simp only [adversarialEOd, cell_average_eq_label δ hδ]
  simp

lemma every_perturbation_dp_half (δ : Obs → ℝ) (hδ : admissible δ) :
    adversarialDP δ = 1 / 2 := by
  rw [adversarialDP, group_average_false δ hδ, group_average_true δ hδ]
  norm_num

def zeroPerturbation : Obs → ℝ := fun _ => 0

lemma zero_perturbation_admissible : admissible zeroPerturbation := by
  intro i
  simp [zeroPerturbation]

def attackValues (loss : (Obs → ℝ) → ℝ) : Set ℝ :=
  {r | ∃ δ : Obs → ℝ, admissible δ ∧ loss δ = r}

theorem actual_maxima :
    IsGreatest (attackValues adversarialEOd) 0 ∧
    IsGreatest (attackValues adversarialDP) (1 / 2) := by
  constructor
  · refine ⟨⟨zeroPerturbation, zero_perturbation_admissible,
        every_perturbation_eod_zero _ zero_perturbation_admissible⟩, ?_⟩
    intro r hr
    obtain ⟨δ, hδ, rfl⟩ := hr
    rw [every_perturbation_eod_zero δ hδ]
  · refine ⟨⟨zeroPerturbation, zero_perturbation_admissible,
        every_perturbation_dp_half _ zero_perturbation_admissible⟩, ?_⟩
    intro r hr
    obtain ⟨δ, hδ, rfl⟩ := hr
    rw [every_perturbation_dp_half δ hδ]

theorem no_positive_pointwise_lower_bound (c : ℝ) (hc : 0 < c) :
    ¬ ∀ δ, admissible δ → c * adversarialDP δ ≤ adversarialEOd δ := by
  intro h
  have hz := h zeroPerturbation zero_perturbation_admissible
  rw [every_perturbation_dp_half _ zero_perturbation_admissible,
    every_perturbation_eod_zero _ zero_perturbation_admissible] at hz
  exact (not_le_of_gt (mul_pos hc (by norm_num))) hz

theorem no_positive_bound_on_maxima (c : ℝ) (hc : 0 < c) :
    ¬ c * (1 / 2 : ℝ) ≤ 0 := by
  exact not_le_of_gt (mul_pos hc (by norm_num))

#print axioms actual_maxima
#print axioms no_positive_pointwise_lower_bound
#print axioms no_positive_bound_on_maxima

end
end W57
