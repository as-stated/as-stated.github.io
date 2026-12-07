import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace CoolingGame

noncomputable section

inductive Link where
  | shared | leftBypass | rightBypass | upper | lower
  deriving DecidableEq
open Link
def route (driver second : Bool) : List Link :=
  match driver, second with
  | false,false => [shared,upper]
  | false,true => [leftBypass,lower]
  | true,false => [shared,lower]
  | true,true => [rightBypass,upper]
def count (link : Link) (a b : Bool) : ℕ :=
  ((route false a) ++ (route true b)).count link
def freeFlow (link : Link) : ℚ :=
  match link with
  | shared => 1/10
  | leftBypass | rightBypass => 1/100
  | upper | lower => 1
def latency (link : Link) (k : ℕ) : ℚ :=
  freeFlow link * (1 + (3/20) * ((k : ℚ)/2)^4)
def marginalCost (link : Link) (k : ℕ) := 2 * latency link k - latency link (k-1)
def utility (driver a b : Bool) : ℚ :=
  1/2 - ((route driver (if driver then b else a)).map
    (fun link => marginalCost link (count link a b))).sum
def potential (a b : Bool) : ℚ := utility false a b + utility true a b

theorem unilateral_change_disagrees_with_printed_potential :
    (∀ a b : Bool, ∀ link : Link, count link a b ≤ 2 ∧ 0 < freeFlow link) ∧
    utility false true false - utility false false false = -2448/16000 ∧
    potential true false - potential false false = -6363/16000 ∧
    utility false true false - utility false false false ≠
      potential true false - potential false false := by
  refine ⟨?_, ?_, ?_, ?_⟩
  · intro a b link
    cases a <;> cases b <;> cases link <;> norm_num [count,route,freeFlow,List.count_cons]
  · norm_num [utility,route,marginalCost,latency,freeFlow,count,List.count_cons]
  · norm_num [potential,utility,route,marginalCost,latency,freeFlow,count,List.count_cons]
  · norm_num [potential,utility,route,marginalCost,latency,freeFlow,count,List.count_cons]

end

end CoolingGame

#print axioms CoolingGame.unilateral_change_disagrees_with_printed_potential

namespace LogitTrap

noncomputable section

def escape (n : ℕ) : ℝ :=
  let t := (n : ℝ)+1
  1/(t * Real.log (t+2) * (t+3))
def tail (n : ℕ) : ℝ :=
  (1/((n:ℝ)+1)+1/((n:ℝ)+2)+1/((n:ℝ)+3))/2
def survival : ℕ → ℝ
  | 0 => 1
  | n+1 => survival n * (1-escape n)

lemma logarithm_bound : 2/3 ≤ Real.log 3 := by
  have h := Real.log_le_sub_one_of_pos (show 0 < (1/3:ℝ) by norm_num)
  rw [Real.log_div (by norm_num) (by norm_num),Real.log_one,zero_sub] at h
  linarith

lemma escape_bound (n : ℕ) : 0 ≤ escape n ∧ escape n ≤ tail n - tail (n+1) := by
  let t : ℝ := (n : ℝ)+1
  have ht : 0 < t := by dsimp [t]; positivity
  have h₁ : 3 ≤ t+2 := by dsimp [t]; linarith [Nat.cast_nonneg (α := ℝ) n]
  have hl : 2/3 ≤ Real.log (t+2) :=
    le_trans logarithm_bound (Real.log_le_log (by norm_num) h₁)
  have hlp : 0 < Real.log (t+2) := by linarith
  have ht3 : 0 < t+3 := by linarith
  change 0 ≤ 1/(t*Real.log (t+2)*(t+3)) ∧
    1/(t*Real.log (t+2)*(t+3)) ≤ tail n-tail (n+1)
  have he : tail n-tail (n+1) = (3/2)/(t*(t+3)) := by
    unfold tail t
    push_cast
    field_simp; ring
  rw [he]
  constructor
  · positivity
  · apply (div_le_div_iff₀ (by positivity) (by positivity)).mpr
    have hh : t*(t+3) ≤ t * ((3/2)*Real.log (t+2)) * (t+3) := by
      have hlog : (1 : ℝ) ≤ (3/2) * Real.log (t+2) := by linarith
      have hm := mul_le_mul_of_nonneg_left hlog (le_of_lt ht)
      simpa only [mul_one] using mul_le_mul_of_nonneg_right hm (le_of_lt ht3)
    nlinarith only [hh]

lemma tail_bound (n : ℕ) : 0 < tail n ∧ tail n ≤ 11/12 := by
  refine ⟨by unfold tail; positivity,?_⟩
  have hn : (0 : ℝ) ≤ n := Nat.cast_nonneg _
  have h (c : ℝ) (hc : 0 < c) : 1/((n : ℝ)+c) ≤ 1/c := by
    apply (div_le_div_iff₀ (by positivity) hc).mpr
    linarith
  unfold tail
  linarith [h 1 zero_lt_one,h 2 (by norm_num),h 3 (by norm_num)]

theorem printed_escape_schedule_leaves_uniformly_positive_survival :
    ∀ n, 1/12 ≤ survival n := by
  have bound : ∀ n, 1/12+tail n ≤ survival n ∧ survival n ≤ 1 := by
    intro n
    induction n with
    | zero => norm_num [tail,survival]
    | succ n ih =>
      have hq := escape_bound n
      have hpos := (tail_bound (n+1)).1
      have hq1 : escape n ≤ 1 := by linarith [(tail_bound n).2]
      rw [survival]
      constructor
      · nlinarith only [mul_le_mul_of_nonneg_right ih.2 hq.1,hq.2,ih.1]
      · exact (mul_le_mul_of_nonneg_right ih.2 (by linarith)).trans (by linarith)
  intro n
  linarith [(bound n).1,(tail_bound n).1]

open CoolingGame CoolingGame.Link

def exactPotential (a b : Bool) : ℚ :=
  -(([shared,leftBypass,rightBypass,upper,lower] : List Link).map
    (fun link => ((List.range (count link a b)).map (fun k => marginalCost link (k+1))).sum)).sum

theorem suboptimal_trap_both_exits_have_same_cost :
    exactPotential true true > exactPotential false false ∧
    exactPotential false false-exactPotential true false = 2448/16000 ∧
    exactPotential false false-exactPotential false true = 2448/16000 ∧
    utility false false false-utility false true false = 2448/16000 ∧
    utility true false false-utility true false true = 2448/16000 := by
  norm_num [exactPotential,utility,marginalCost,latency,route,freeFlow,count,List.count_cons,List.range_succ]

theorem calendar_time_logit_escape_matches_survival (n : ℕ) :
    let t := (n : ℝ)+1
    let d := (2448/16000 : ℝ)
    (1/(t*Real.log (t+2))) *
      (1/(1+Real.exp ((Real.log (t+2)/d)*d))) = LogitTrap.escape n := by
  dsimp only
  rw [div_mul_cancel₀ _ (by norm_num),Real.exp_log (by positivity)]
  unfold LogitTrap.escape
  have he : 1+((n:ℝ)+1+2) = (n:ℝ)+1+3 := by ring
  rw [he,one_div_mul_one_div]

theorem checked_maxima_and_cooling_depth :
    (∀ a b : Bool, (a,b) ≠ (true,true) → exactPotential a b < exactPotential true true) ∧
    (∀ a b : Bool, (a,b) ≠ (true,true) → potential a b < potential true true) ∧
    (0 : ℚ) < 2448/16000 ∧
    (2 : ℚ)*(2448/32000) ≤ potential false false - potential true false ∧
    (2 : ℚ)*(2448/32000) ≤ exactPotential false false - exactPotential true false := by
  refine ⟨?_,?_,by norm_num,?_,?_⟩
  · intro a b h
    cases a <;> cases b <;> norm_num [exactPotential,marginalCost,latency,route,freeFlow,count,
      List.count_cons,List.range_succ] at *
  · intro a b h
    cases a <;> cases b <;> norm_num [potential,utility,marginalCost,latency,route,freeFlow,count,
      List.count_cons] at *
  · norm_num [potential,utility,marginalCost,latency,route,freeFlow,count,List.count_cons]
  · norm_num [exactPotential,marginalCost,latency,route,freeFlow,count,List.count_cons,List.range_succ]

end

end LogitTrap

#print axioms LogitTrap.logarithm_bound
#print axioms LogitTrap.escape_bound
#print axioms LogitTrap.tail_bound
#print axioms LogitTrap.printed_escape_schedule_leaves_uniformly_positive_survival


#print axioms LogitTrap.suboptimal_trap_both_exits_have_same_cost
#print axioms LogitTrap.calendar_time_logit_escape_matches_survival

#print axioms LogitTrap.checked_maxima_and_cooling_depth
