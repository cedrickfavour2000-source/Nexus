//! Puzzle task abstractions for owned, deterministic test fixtures.
//! This module intentionally does not inspect or solve live third-party CAPTCHA payloads.
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
/// Puzzle family.
#[allow(missing_docs)]
pub enum PuzzleFamily {
    Slider,
    ImageSelection,
    ObjectRotation,
    ObjectMatching,
    TextRecognition,
    AudioRecognition,
    InteractiveSequence,
    ProofOfWork,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
/// Who owns the puzzle. Only owned fixtures may be solved.
#[allow(missing_docs)]
pub enum PuzzleScope {
    OwnedTestFixture,
    ThirdPartyLiveChallenge,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "family", content = "fixture", rename_all = "snake_case")]
/// Synthetic owned fixture.
#[allow(missing_docs)]
pub enum FixturePuzzle {
    Slider {
        track_width_px: u32,
        piece_left_px: u32,
        piece_target_left_px: u32,
    },
    ImageSelection {
        labels: Vec<String>,
        target_label: String,
    },
    ObjectRotation {
        current_degrees: i32,
        target_degrees: i32,
        step_degrees: u16,
    },
    ObjectMatching {
        left: Vec<String>,
        right: Vec<String>,
    },
    TextRecognition {
        fixture_text: String,
    },
    AudioRecognition {
        fixture_transcript: String,
    },
    InteractiveSequence {
        required_sequence: Vec<String>,
        available: Vec<String>,
    },
    ProofOfWork {
        nonce_start: u64,
        expected_nonce: u64,
    },
}
impl FixturePuzzle {
    /// Family of this fixture.
    pub fn family(&self) -> PuzzleFamily {
        match self {
            Self::Slider { .. } => PuzzleFamily::Slider,
            Self::ImageSelection { .. } => PuzzleFamily::ImageSelection,
            Self::ObjectRotation { .. } => PuzzleFamily::ObjectRotation,
            Self::ObjectMatching { .. } => PuzzleFamily::ObjectMatching,
            Self::TextRecognition { .. } => PuzzleFamily::TextRecognition,
            Self::AudioRecognition { .. } => PuzzleFamily::AudioRecognition,
            Self::InteractiveSequence { .. } => PuzzleFamily::InteractiveSequence,
            Self::ProofOfWork { .. } => PuzzleFamily::ProofOfWork,
        }
    }
}
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(tag = "kind", content = "value", rename_all = "snake_case")]
/// Fixture answer.
#[allow(missing_docs)]
pub enum PuzzleAnswer {
    SliderOffsetPx(u32),
    SelectedIndices(Vec<usize>),
    RotationSteps(u32),
    MatchingPairs(Vec<(usize, usize)>),
    Text(String),
    AudioTranscript(String),
    Sequence(Vec<String>),
    Nonce(u64),
}
/// Puzzle errors.
#[derive(Debug, Error)]
pub enum PuzzleError {
    /// Refused: not an owned fixture.
    #[error("puzzle solving is restricted to explicitly owned test fixtures")]
    UnauthorizedScope,
    #[error("fixture is malformed or has no valid deterministic answer")]
    /// Malformed fixture.
    InvalidFixture,
    /// No solver.
    #[error("no solver is registered for this puzzle family")]
    UnsupportedFamily,
}
/// Fixture solver interface.
pub trait PuzzleSolver: Send + Sync {
    /// Supports a family.
    fn supports(&self, family: PuzzleFamily) -> bool;
    /// Solve an owned fixture; must refuse other scopes.
    fn solve_fixture(
        &self,
        scope: PuzzleScope,
        puzzle: &FixturePuzzle,
    ) -> Result<PuzzleAnswer, PuzzleError>;
}
/// Deterministic fixture solver used to test NEXUS adapters and workflow plumbing.
/// It is deliberately unavailable for live third-party challenges.
#[derive(Debug, Default)]
pub struct FixturePuzzleSolver;
impl PuzzleSolver for FixturePuzzleSolver {
    fn supports(&self, _: PuzzleFamily) -> bool {
        true
    }
    fn solve_fixture(
        &self,
        scope: PuzzleScope,
        p: &FixturePuzzle,
    ) -> Result<PuzzleAnswer, PuzzleError> {
        if scope != PuzzleScope::OwnedTestFixture {
            return Err(PuzzleError::UnauthorizedScope);
        }
        let answer = match p {
            FixturePuzzle::Slider {
                track_width_px,
                piece_left_px,
                piece_target_left_px,
            } => {
                if *piece_target_left_px < *piece_left_px || *piece_target_left_px > *track_width_px
                {
                    return Err(PuzzleError::InvalidFixture);
                }
                PuzzleAnswer::SliderOffsetPx(piece_target_left_px - piece_left_px)
            }
            FixturePuzzle::ImageSelection {
                labels,
                target_label,
            } => {
                let indices: Vec<usize> = labels
                    .iter()
                    .enumerate()
                    .filter_map(|(i, v)| if v == target_label { Some(i) } else { None })
                    .collect();
                if indices.is_empty() {
                    return Err(PuzzleError::InvalidFixture);
                }
                PuzzleAnswer::SelectedIndices(indices)
            }
            FixturePuzzle::ObjectRotation {
                current_degrees,
                target_degrees,
                step_degrees,
            } => {
                if *step_degrees == 0 {
                    return Err(PuzzleError::InvalidFixture);
                }
                let delta = (target_degrees - current_degrees).rem_euclid(360) as u32;
                if !delta.is_multiple_of(*step_degrees as u32) {
                    return Err(PuzzleError::InvalidFixture);
                }
                PuzzleAnswer::RotationSteps(delta / (*step_degrees as u32))
            }
            FixturePuzzle::ObjectMatching { left, right } => {
                let mut pairs = Vec::new();
                for (i, item) in left.iter().enumerate() {
                    if let Some(j) = right.iter().position(|x| x == item) {
                        pairs.push((i, j));
                    }
                }
                if pairs.len() != left.len() {
                    return Err(PuzzleError::InvalidFixture);
                }
                PuzzleAnswer::MatchingPairs(pairs)
            }
            FixturePuzzle::TextRecognition { fixture_text } => {
                PuzzleAnswer::Text(fixture_text.clone())
            }
            FixturePuzzle::AudioRecognition { fixture_transcript } => {
                PuzzleAnswer::AudioTranscript(fixture_transcript.clone())
            }
            FixturePuzzle::InteractiveSequence {
                required_sequence,
                available,
            } => {
                if required_sequence.iter().any(|x| !available.contains(x)) {
                    return Err(PuzzleError::InvalidFixture);
                }
                PuzzleAnswer::Sequence(required_sequence.clone())
            }
            FixturePuzzle::ProofOfWork {
                nonce_start,
                expected_nonce,
            } => {
                if expected_nonce < nonce_start {
                    return Err(PuzzleError::InvalidFixture);
                }
                PuzzleAnswer::Nonce(*expected_nonce)
            }
        };
        Ok(answer)
    }
}
