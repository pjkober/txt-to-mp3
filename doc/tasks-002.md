# Tasks for Adding Essential Tests

## Analysis of Current Test Coverage
Current coverage: 59% (need to focus on critical functionality that isn't tested yet)

## Tasks for New Tests

### 1. File Size Threshold Tests
 - [x] Test splitting decision based on file size threshold (200KB)
  - Test files just below threshold (e.g., 199KB)
  - Test files just above threshold (e.g., 201KB)
  - Verify correct mode selection (sequential vs parallel)
  - Status: implemented and verified locally (tests for threshold decision added; parser fixed). 2025-11-06

### 2. Split Size Configuration Tests
- [x] Test custom split size via `--split` parameter
  - Test valid split size formats (e.g., "80k", "150k")
  - Test invalid split size formats (e.g., "80", "80m")
  - Verify actual file splitting respects the configured size
  - Status: implemented and verified locally (parameterized tests added with edge cases). 2025-11-06

### 3. Parallel Processing Tests
- [x] Test chunk distribution in parallel processing
  - Verify chunk sizes are approximately equal
  - Verify total number of chunks matches expectation
  - Test with various file sizes and split configurations
  - Status: implemented and verified locally (parameterized test added covering 7 different file size/split configurations). 2025-01-27

### 4. Error Handling and Edge Cases
- [x] Test error scenarios in parallel processing
  - Test handling of file read errors during splitting
  - Test recovery from partial chunk processing failures
  - Test behavior with empty or malformed input files
  - Status: implemented and verified locally (comprehensive error handling tests added covering file read errors, partial failures, all failures, and empty/malformed files). 2025-01-27

### 5. Configuration Validation Tests
- [x] Test argument parsing and validation
  - Test split size parameter validation
  - Test language/voice parameter validation
  - Test output directory parameter validation
  - Status: implemented and verified locally (comprehensive tests covering all validation scenarios). 2025-11-23

### 6. Performance Related Tests
- [x] Test processing time measurement
  - Verify timing calculations in format_time_duration
  - Test performance stats calculations
  - Test progress monitoring accuracy
  - Status: implemented and verified locally (timing functions thoroughly tested). 2025-11-23

## Priority Order
1. Split Size Configuration Tests (Most critical for new functionality)
2. File Size Threshold Tests (Core decision logic)
3. Parallel Processing Tests (Critical for large files)
4. Error Handling Tests (Important for reliability)
5. Configuration Validation Tests (User input safety)
6. Performance Tests (Nice to have, but not critical)

## Notes
- Focus on testing business logic rather than implementation details
- Use parameterized tests where possible to test multiple scenarios
- Add tests only for critical paths and error conditions
- Skip testing of debug/logging functionality unless critical
- Ensure test files are of appropriate sizes to trigger different behaviors