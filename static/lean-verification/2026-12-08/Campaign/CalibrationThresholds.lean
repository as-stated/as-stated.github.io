import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace CalibrationThresholds

noncomputable section

def scores : List (List ℕ) :=
  [[620,682,698],[630,681,689],[640,672,688],[650,671,679],
   [660,664,676],[724,637,639],[730,634,636],[740,629,631]]
def countBelow (xs : List ℕ) (t : ℕ) := (xs.filter (· ≤ t)).length
def noisy := scores.map (·.head!)
def randomCount := countBelow scores.flatten
def noisyCount := countBelow noisy
def cleanEstimate (n k a b : ℚ) := 2 * (a / n) - b / (n * k)
def cleanEstimateReal (q : ℝ) : ℝ :=
  2 * ((if (1/4 : ℝ) ≤ q then 1 else 0) / 1) -
    ((if (1/4 : ℝ) ≤ q then 1 else 0) + (if (3/4 : ℝ) ≤ q then 1 else 0)) / 2

theorem finite_table_reverses_threshold_comparison :
    (scores.all fun row => row.length == 3 && row.sum == 2000 &&
      row.all (fun s => decide (0 < s ∧ s < 1000))) = true ∧
    scores.flatten.Nodup ∧
    noisy[3]! = 650 ∧ noisy[4]! = 660 ∧
    noisyCount 650 = 4 ∧ noisyCount 660 = 5 ∧
    2 * randomCount 650 < 24 ∧
    2 * randomCount 660 < 24 ∧
    6 * noisyCount 682 = 12 + randomCount 682 ∧
    (scores.flatten.filter (fun q =>
      6 * noisyCount q = 12 + randomCount q)) = [682] := by
  decide

theorem prescribed_grid_winner_reverses_both_noisy_orderings :
    (scores.flatten.filter (fun q => 640 ≤ q ∧ q ≤ 724 ∧
      6 * noisyCount q = 12 + randomCount q)) = [682] ∧
    cleanEstimate 8 3 (noisyCount 682) (randomCount 682) = 1/2 ∧
    (randomCount 650 : ℚ) / 24 < 1/2 ∧ (randomCount 660 : ℚ) / 24 < 1/2 ∧
    650 < 682 ∧ 660 < 682 := by
  have h1 : noisyCount 682 = 5 := by decide
  have h2 : randomCount 682 = 18 := by decide
  have h3 : randomCount 650 = 10 := by decide
  have h4 : randomCount 660 = 11 := by decide
  refine ⟨by decide, ?_, ?_, ?_, by decide, by decide⟩
  all_goals norm_num [cleanEstimate,h1,h2,h3,h4]

theorem one_observation_equality_has_no_real_solution :
    (0 : ℝ) < 1/4 ∧ (3/4 : ℝ) < 1 ∧ (1/4 : ℝ) + 3/4 = 1 ∧
    ¬ ∃ q : ℝ, cleanEstimateReal q = 1/2 := by
  refine ⟨by norm_num, by norm_num, by norm_num, ?_⟩
  rintro ⟨q,h⟩
  by_cases hlo : (1/4 : ℝ) ≤ q <;> by_cases hhi : (3/4 : ℝ) ≤ q
  · norm_num [cleanEstimateReal, hlo, hhi] at h
  · norm_num [cleanEstimateReal, hlo, hhi] at h
  · exact hlo (by linarith)
  · norm_num [cleanEstimateReal, hlo, hhi] at h

end

end CalibrationThresholds

#print axioms CalibrationThresholds.finite_table_reverses_threshold_comparison
#print axioms CalibrationThresholds.one_observation_equality_has_no_real_solution




#print axioms CalibrationThresholds.prescribed_grid_winner_reverses_both_noisy_orderings
