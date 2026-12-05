import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum

/-!
TA-2026-023, claim c1. One fixed true-one user under OUE, as in Eq. (2)–(4).
The report mass is derived from the printed p/q mechanism; no input sampling
variation is included.
-/
namespace AsStatedLean.SecondWave.W58
noncomputable section

def ε : ℝ := Real.log 3
def p : ℝ := 1 / 2
def q : ℝ := 1 / (Real.exp ε + 1)

def reportProbOne (inputBit : Bool) : ℝ := if inputBit then p else q

def reportMass (inputBit reportedBit : Bool) : ℝ :=
  if reportedBit then reportProbOne inputBit else 1 - reportProbOne inputBit

def reportValue (y : Bool) : ℝ := if y then 1 else 0

def estimator (y : Bool) : ℝ := (reportValue y - q) / (p - q)

def expectation (X : Bool → ℝ) : ℝ :=
  X false * reportMass true false + X true * reportMass true true

def variance (X : Bool → ℝ) : ℝ := expectation (fun y => (X y - expectation X) ^ 2)

def printedVariance : ℝ := (1 : ℝ) * (4 * Real.exp ε) / (Real.exp ε - 1) ^ 2

lemma epsilon_positive : 0 < ε := by
  dsimp [ε]
  exact Real.log_pos (by norm_num)

lemma exp_epsilon : Real.exp ε = 3 := by
  dsimp [ε]
  exact Real.exp_log (by norm_num)

lemma q_eq_quarter : q = 1 / 4 := by
  simp [q, exp_epsilon]
  norm_num

lemma report_prob_one_true : reportProbOne true = 1 / 2 := by
  simp [reportProbOne, p]

lemma report_prob_one_false : reportProbOne false = 1 / 4 := by
  simp [reportProbOne, q_eq_quarter]

lemma report_mass_true_input_false : reportMass true false = 1 / 2 := by
  simp [reportMass, reportProbOne, p]
  norm_num

lemma report_mass_true_input_true : reportMass true true = 1 / 2 := by
  simp [reportMass, reportProbOne, p]

lemma report_mass_false_input_false : reportMass false false = 3 / 4 := by
  change 1 - reportProbOne false = 3 / 4
  rw [report_prob_one_false]
  norm_num

lemma report_mass_false_input_true : reportMass false true = 1 / 4 := by
  simp [reportMass, report_prob_one_false]

lemma expectation_true_input_eq_half_sum (X : Bool → ℝ) :
    expectation X = (X false + X true) / 2 := by
  unfold expectation
  rw [report_mass_true_input_false, report_mass_true_input_true]
  ring

lemma estimator_false : estimator false = -1 := by
  simp [estimator, reportValue, p, q_eq_quarter]
  norm_num

lemma estimator_true : estimator true = 3 := by
  simp [estimator, reportValue, p, q_eq_quarter]
  norm_num

lemma estimator_mean : expectation estimator = 1 := by
  rw [expectation_true_input_eq_half_sum, estimator_false, estimator_true]
  norm_num

lemma estimator_variance : variance estimator = 4 := by
  unfold variance
  rw [estimator_mean, expectation_true_input_eq_half_sum]
  rw [estimator_false, estimator_true]
  norm_num

lemma equation_four_value : printedVariance = 3 := by
  simp [printedVariance, exp_epsilon]
  norm_num

theorem equation_four_fails_for_fixed_true_one : variance estimator ≠ printedVariance := by
  rw [estimator_variance, equation_four_value]
  norm_num

#print axioms report_mass_true_input_false
#print axioms estimator_mean
#print axioms estimator_variance
#print axioms equation_four_fails_for_fixed_true_one

end
end W58
