import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace RoutePotential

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

end RoutePotential

#print axioms RoutePotential.unilateral_change_disagrees_with_printed_potential
