# Optical admission, drain and queue assumptions

## State and accounting

The model runs in a single SST process. A plane registry is shared by its endpoints, instrumented OCS and controller. Every successful `SimpleNetwork::send` creates a unique admission record with task, destination, byte count and plane. This includes packets sitting in NIC output buffers, adapter queues and links. Unadmitted software requests are not counted as network occupancy.

The receive callback retains the baseline's explicit final-flit delay. Only the receive-tail event retires the admission record. A missing record, repeat, wrong destination, wrong size or byte-accounting underflow aborts the simulation. The unchanged DAG coordinator completes a send only after all its bytes arrive.

A request closes admission for the entire affected plane. Already admitted traffic continues under the old matching. Drain completes only when:

1. Every admitted packet has reached its receive tail.
2. The OCS has no outstanding per-packet return-credit records.
3. The last forwarded OCS credit has had its full 50 ns return-link delay.

The controller then installs the new reciprocal matching, keeps injection closed for the configured recovery duration, and wakes compatible pending flows. A 1 ps timebase and 1 ns drain polling are used; polling can add less than 1 ns. Requests that overlap the preceding drain/recovery interval abort rather than silently moving the schedule.

## Credit safety

`optical_switch.cc` is a local adaptation of `/opt/e6488/ocs-element/matching_switch.cc`. It retains the course switch's FIFO association between each forwarded packet and the ingress port to which its credit belongs. Credits never follow a newly selected matching. The gate additionally waits for the OCS credit records to empty and the forwarded credits to reach their old ingress adapters before remapping.

Endpoint/adapter credits on the zero-propagation host links remain local to the same NIC and adapter; they do not traverse the changed OCS mapping. Receive-tail drain establishes that no old data remains in those queues. The model does not reset credits at remap. This is a simulation-level safety protocol, not a measured hardware control protocol. The 50 ns credit guard must change with the optical access-link latency.

## Queue ledger and comparison limits

Each optical endpoint has one Merlin linkcontrol plus a **two-port Merlin adapter**. Every NIC input/output queue and each adapter port's input/output queue uses the configured buffer parameter, one VN/VC, and 8-byte flits. At 2 MB this is 4 MB of NIC capacity plus 8 MB of adapter capacity per endpoint/plane; at 64 KiB it is 128 KiB plus 256 KiB. These are configured capacities, not measured occupancy. See `queue_ledger.csv`.

The frozen electrical star has a NIC and one central switch port per GPU: 4 MB of NIC queues plus 4 MB of switch-port queues at its 2 MB setting. Replicating the current optical adapter eight times would therefore allocate 96 MB/GPU of NIC-plus-adapter capacity, versus 8 MB/GPU in that electrical model. That prospective difference must not be hidden in a matched table. Equal port bandwidth alone does not make buffer resources equal.

For an end-to-end optical path, data can occupy the source NIC output, source adapter host input and optical output, destination adapter optical input and host output, and destination NIC input. The OCS itself stores no data queue. Pending flow descriptors outside the NICs are unbounded in both baseline and optical endpoints; they are logical workload requests, not physical buffers.

All host and optical links are 100 Gb/s; adapter crossbar bandwidth is configured as 100 Gb/s. Host propagation and configured adapter input/output latency are zero. Two 50 ns optical access links give 100 ns path propagation. The measured transparent path adds 3.04 ns above serialization plus propagation; its internal Merlin contribution has not been decomposed. This residual is retained and reported, not subtracted.

Before the training comparison, include an electrical control with equivalent adapters or explicitly normalized aggregate queue budgets, plus buffer sensitivity. Keep the original electrical result as a separately labeled reference. Do not interpret a queue-induced delay difference as an isolation benefit.

## Validation scope

`gated_network.py` uses two physically independent four-endpoint planes (ranks 0–3 and 4–7), with **one NIC per endpoint**. It proves plane-local gating and continued unrelated traffic; it does not yet prove multiple ports sharing a GPU or fixed-PP traffic on the same GPU.

Four 8 MiB old-matching flows and four 8 MiB new-matching flows create bidirectional backlog. Matching changes are requested at 1 µs, 2 ms and 4 ms. The first request has both admitted packets and unadmitted software backlog. Old traffic resumes after the old matching returns. A 64 MiB transfer on the other plane spans the interruptions, with an ungated reference at each frame/buffer setting. A compute task also exercises the common executor.

Tests cover 1 KiB/8 KiB frames, 64 KiB/2 MB buffers, and 0/100 µs recovery; the calibration additionally covers 64 KiB frames. The final independent transfer deliberately dominates makespan: these are correctness tests, not speedup benchmarks. The fixed request schedule is a test controller, not a workload-aware scheduling policy.

No optical loss, laser power, BER, FEC, recovery measurement, MPI overhead, numerical GPU training or multi-process SST support is claimed. Drain duration comes from simulated admitted traffic; recovery is an explicit input. Both earlier checkpoints and the installed course element are unchanged.
