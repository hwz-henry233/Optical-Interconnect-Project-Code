CXX := $(shell sst-config --CXX)
CXXFLAGS := $(shell sst-config --ELEMENT_CXXFLAGS) -std=c++17 -I/opt/sst/elements/include
LDFLAGS := $(shell sst-config --ELEMENT_LDFLAGS)
libproject_a_dag.so: dag.cc optical_switch.cc gate.cc plane.h
	$(CXX) $(CXXFLAGS) $(LDFLAGS) -o $@ dag.cc optical_switch.cc gate.cc
