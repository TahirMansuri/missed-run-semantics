// Harness around Temporal's unmodified ProcessBuffer (scheduler/buffer.go,
// copied verbatim from temporalio/temporal main, service/worker/scheduler/buffer.go).
// The surrounding loop follows processTimeRange/addStart/processBuffer in
// service/worker/scheduler/workflow.go with catchup window = infinity.
package main

import (
	"encoding/json"
	"fmt"
	"os"

	enumspb "go.temporal.io/api/enums/v1"
	"harness/scheduler"
)

type start struct {
	nominal int
	policy  enumspb.ScheduleOverlapPolicy
}

func (s *start) GetOverlapPolicy() enumspb.ScheduleOverlapPolicy { return s.policy }

type out struct {
	Policy  string      `json:"policy"`
	Down    []int       `json:"down"`
	Durs    []int       `json:"durs"`
	Started map[int]int `json:"started"`
	Killed  []int       `json:"killed"`
}

const H, P, D, MAXDOWN = 8, 2, 3, 3

func combos(n, k, from int, cur []int, f func([]int)) {
	if k == 0 {
		f(append([]int(nil), cur...))
		return
	}
	for i := from; i <= n; i++ {
		combos(n, k-1, i+1, append(cur, i), f)
	}
}

func run(pol enumspb.ScheduleOverlapPolicy, down map[int]bool, dur map[int]int) (map[int]int, []int) {
	type running struct{ nominal, end int }
	var runs []running
	var buffer []*start
	started := map[int]int{}
	var killed []int
	last := 0
	resolve := func(p enumspb.ScheduleOverlapPolicy) enumspb.ScheduleOverlapPolicy { return p }
	for n := 1; n <= H; n++ {
		var keep []running
		for _, r := range runs {
			if n < r.end {
				keep = append(keep, r)
			}
		}
		runs = keep
		if down[n] {
			continue
		}
		for t := last + 1; t <= n; t++ {
			if t%P == 0 {
				buffer = append(buffer, &start{t, pol})
			}
		}
		last = n
		for iter := 0; iter < 10; iter++ {
			if len(buffer) == 0 {
				break
			}
			res := scheduler.ProcessBuffer(buffer, len(runs) > 0, resolve)
			buffer = res.NewBuffer
			sts := res.OverlappingStarts
			if res.NonOverlappingStart != nil {
				sts = append(sts, res.NonOverlappingStart)
			}
			for _, s := range sts {
				started[s.nominal] = n
				runs = append(runs, running{s.nominal, n + dur[s.nominal]})
			}
			if res.NeedTerminate || res.NeedCancel {
				for _, r := range runs {
					killed = append(killed, r.nominal)
				}
				runs = nil
				continue // re-process buffer now that nothing is running
			}
			break
		}
	}
	return started, killed
}

func main() {
	pols := map[string]enumspb.ScheduleOverlapPolicy{
		"Skip": enumspb.SCHEDULE_OVERLAP_POLICY_SKIP, "BufferOne": enumspb.SCHEDULE_OVERLAP_POLICY_BUFFER_ONE,
		"BufferAll": enumspb.SCHEDULE_OVERLAP_POLICY_BUFFER_ALL, "TerminateOther": enumspb.SCHEDULE_OVERLAP_POLICY_TERMINATE_OTHER,
		"AllowAll": enumspb.SCHEDULE_OVERLAP_POLICY_ALLOW_ALL,
	}
	enc := json.NewEncoder(os.Stdout)
	noms := []int{}
	for t := P; t <= H; t += P {
		noms = append(noms, t)
	}
	for name, pol := range pols {
		for k := 0; k <= MAXDOWN; k++ {
			combos(H, k, 1, nil, func(dl []int) {
				down := map[int]bool{}
				for _, d := range dl {
					down[d] = true
				}
				total := 1
				for range noms {
					total *= D
				}
				for c := 0; c < total; c++ {
					dur := map[int]int{}
					ds := []int{}
					x := c
					for _, t := range noms {
						dur[t] = x%D + 1
						ds = append(ds, x%D+1)
						x /= D
					}
					st, kl := run(pol, down, dur)
					if err := enc.Encode(out{name, dl, ds, st, kl}); err != nil {
						fmt.Fprintln(os.Stderr, err)
						os.Exit(1)
					}
				}
			})
		}
	}
}
