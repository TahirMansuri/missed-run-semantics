// Minimal stand-in for go.temporal.io/api/enums/v1 (generated protobuf code is
// not reachable from this build environment). Type and values copied from
// temporalio/api-go enums/v1/schedule.pb.go.
package enums

type ScheduleOverlapPolicy int32

const (
	SCHEDULE_OVERLAP_POLICY_UNSPECIFIED     ScheduleOverlapPolicy = 0
	SCHEDULE_OVERLAP_POLICY_SKIP            ScheduleOverlapPolicy = 1
	SCHEDULE_OVERLAP_POLICY_BUFFER_ONE      ScheduleOverlapPolicy = 2
	SCHEDULE_OVERLAP_POLICY_BUFFER_ALL      ScheduleOverlapPolicy = 3
	SCHEDULE_OVERLAP_POLICY_CANCEL_OTHER    ScheduleOverlapPolicy = 4
	SCHEDULE_OVERLAP_POLICY_TERMINATE_OTHER ScheduleOverlapPolicy = 5
	SCHEDULE_OVERLAP_POLICY_ALLOW_ALL       ScheduleOverlapPolicy = 6
)
