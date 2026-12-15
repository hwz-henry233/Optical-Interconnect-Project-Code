CXX := $(shell sst-config --CXX)
CXXFLAGS := $(shell sst-config --ELEMENT_CXXFLAGS) -I/opt/sst/elements/include
LDFLAGS := $(shell sst-config --ELEMENT_LDFLAGS)
libproject_a_dag.so: dag.cc
	$(CXX) $(CXXFLAGS) $(LDFLAGS) -o $@ $<
