"""Create a private course-derived endpoint with raw receive-tail completion.

Leaves the installed reconfig library untouched. Single-process SST only,
as inherited global flow accounting is not distributed across MPI ranks.
"""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parent
dest = root/'endpoint'; dest.mkdir(exist_ok=True)
src = Path('/opt/e6488/ocs-element')
hashes = {}
for name in ['segmented_trace_endpoint.h','segmented_trace_endpoint.cc']:
    data = (src/name).read_text()
    hashes[name] = hashlib.sha256(data.encode()).hexdigest()
    data = data.replace('Reconfig', 'ProjectATrace').replace('"reconfig",', '"project_a_trace",')
    if name.endswith('.h'):
        anchor = 'class SegmentedTraceEndpoint : public SST::Component {'
        addition = '''class RawArrivalEvent : public SST::Event {
public:
    int flow_id = -1;
    RawArrivalEvent() = default;
    explicit RawArrivalEvent(int id) : flow_id(id) {}
    void serialize_order(SST::Core::Serialization::serializer& ser) override {
        SST::Event::serialize_order(ser);
        SST_SER(flow_id);
    }
    ImplementSerializable(ProjectATrace::RawArrivalEvent)
};

'''
        assert anchor in data
        data = data.replace(anchor, addition+anchor)
        anchor = '        {"id", "Endpoint id."},'
        assert anchor in data
        data = data.replace(anchor, anchor+'\n        {"rx_tail_rate_gbps", "Actual receiver link rate; raw packets complete after tail serialization.", "100"},')
        data = data.replace('    SST::Link* timing_link = nullptr;',
            '    SST::Link* raw_tail_link = nullptr;\n    uint64_t rx_flit_ps = 0;\n    void raw_arrive(SST::Event* ev);\n    SST::Link* timing_link = nullptr;')
    else:
        anchor = '    base_tc = registerTimeBase("1ps", false);'
        addition = '''
    double rx_rate = params.find<double>("rx_tail_rate_gbps", 100.0);
    if (!std::isfinite(rx_rate) || rx_rate <= 0)
        out.fatal(CALL_INFO, -1, "rx_tail_rate_gbps must be positive\\n");
    // Match Merlin's negotiated 8-byte flit timebase at these exact rates.
    rx_flit_ps = static_cast<uint64_t>(std::llround(64000.0 / rx_rate));
    if (!rx_flit_ps) out.fatal(CALL_INFO, -1, "rx flit time is below 1 ps\\n");
    raw_tail_link = configureSelfLink("raw_tail", base_tc,
        new Event::Handler<SegmentedTraceEndpoint, &SegmentedTraceEndpoint::raw_arrive>(this));
'''
        assert anchor in data
        data = data.replace(anchor, anchor+addition)
        old = '''            auto found = flows.find(flow_id);
            if ( found != flows.end() ) {
                FlowMeta& meta = found->second;
                meta.received_packets++;
                if ( meta.received_packets == meta.expected_packets ) {
                    meta.finish_ps = getCurrentSimTime(base_tc);
                    record_flow_completion(flow_id, meta.finish_ps, meta.received_packets);
                }
            }'''
        assert data.count(old) == 1
        data = data.replace(old, '''            const uint64_t flits = (req->size_in_bits + 63) / 64;
            raw_tail_link->send(flits * rx_flit_ps, new RawArrivalEvent(flow_id));''')
        data += '''
void SegmentedTraceEndpoint::raw_arrive(SST::Event* ev)
{
    auto* arrival = static_cast<RawArrivalEvent*>(ev);
    const int flow_id = arrival->flow_id;
    delete arrival;
    auto found = flows.find(flow_id);
    if (found == flows.end()) return;
    FlowMeta& meta = found->second;
    ++meta.received_packets;
    if (meta.received_packets == meta.expected_packets) {
        meta.finish_ps = getCurrentSimTime(base_tc);
        record_flow_completion(flow_id, meta.finish_ps, meta.received_packets);
    }
}
'''
    (dest/name).write_text(data)
(dest/'upstream_sha256.json').write_text(json.dumps(hashes, indent=2))
makefile=(src/'Makefile').read_text().replace('LIB ?= reconfig','LIB ?= project_a_trace')
begin=makefile.index('SRCS :='); end=makefile.index('OBJS :=')
makefile=makefile[:begin]+'SRCS := segmented_trace_endpoint.cc\n'+makefile[end:]
(dest/'Makefile').write_text(makefile)
print('Prepared isolated project_a_trace endpoint; original course components unchanged.')
