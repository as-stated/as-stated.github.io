import Lean

/-!
Run 07 R07-C1, Liu--Qiu--Liu, Theorem 3.1.
All five state coordinates are multiplied by eight. The source's combined
human cap is then 16, its media cap is 24, and eight times the printed
media derivative is the integer expression below. This certificate checks
admissibility and a strictly outward media derivative at the cap.
The ODE boundary-exit inference and full model are outside this Lean file.
-/

namespace Run07Media

def lambda1 : Int := 1
def lambda2 : Int := 1
def d : Int := 1
def mu1 : Int := 2
def mu2 : Int := 1
def tau : Int := 1

def s1Scaled : Int := 1
def i1Scaled : Int := 12
def s2Scaled : Int := 1
def i2Scaled : Int := 1
def mediaScaled : Int := 24

def humanTotalScaled : Int :=
  s1Scaled + i1Scaled + s2Scaled + i2Scaled

def mediaRhsScaled : Int :=
  mu1 * i1Scaled + mu2 * i2Scaled - tau * mediaScaled

theorem positive_parameters :
    0 < lambda1 ∧ 0 < lambda2 ∧ 0 < d ∧
    0 < mu1 ∧ 0 < mu2 ∧ 0 < tau := by
  decide

theorem positive_state :
    0 < s1Scaled ∧ 0 < i1Scaled ∧ 0 < s2Scaled ∧
    0 < i2Scaled ∧ 0 < mediaScaled := by
  decide

theorem inside_human_cap :
    humanTotalScaled = 15 ∧
    humanTotalScaled < 8 * (lambda1 + lambda2) / d := by
  decide

theorem at_media_cap :
    mediaScaled =
      8 * (mu1 * lambda1 + mu2 * lambda2) / (tau * d) := by
  decide

theorem outward_media_derivative :
    mediaRhsScaled = 1 ∧ 0 < mediaRhsScaled := by
  decide

#print axioms positive_parameters
#print axioms positive_state
#print axioms inside_human_cap
#print axioms at_media_cap
#print axioms outward_media_derivative

end Run07Media
