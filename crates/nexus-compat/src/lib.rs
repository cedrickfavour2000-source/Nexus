//! Compatibility report types. Harnesses will execute against real engine CDP.
#[derive(Debug, Clone)]
pub struct CheckResult { pub suite: String, pub test: String, pub passed: bool, pub detail: String }
#[derive(Debug, Default)]
pub struct CompatibilityReport { pub checks: Vec<CheckResult> }
impl CompatibilityReport {
    pub fn pass_rate(&self, suite: &str) -> Option<f64> {
        let v: Vec<_> = self.checks.iter().filter(|x| x.suite == suite).collect();
        if v.is_empty() { None } else { Some(v.iter().filter(|x| x.passed).count() as f64 / v.len() as f64) }
    }
}
