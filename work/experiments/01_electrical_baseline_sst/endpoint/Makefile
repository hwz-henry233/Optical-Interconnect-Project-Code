# Builds an SST element library, lib$(LIB).so, against the installed SST core and elements.
# In this folder it builds the group's OCS library (reconfig), which the image already loads.
#
#   make             compile lib$(LIB).so
#   make install     copy it to /work/sst-lib; SST searches that folder in every container (SST_LIB_PATH),
#                    so the library needs no registration and is kept when the container exits
#   sst-info $(LIB)  list its components and parameters
#
# For a new component: copy this Makefile to a folder under /work, list your .cc files in SRCS,
# set LIB to the library name in your SST_ELI_REGISTER_COMPONENT lines, and run make install.

SST_ELEMENTS_HOME ?= /opt/sst/elements
# LIB must match the library name used in SST_ELI_REGISTER_COMPONENT.
LIB ?= project_a_trace
INSTALL_DIR ?= /work/sst-lib

CXX      := $(shell sst-config --CXX)
CXXFLAGS := $(shell sst-config --ELEMENT_CXXFLAGS) -I$(SST_ELEMENTS_HOME)/include
LDFLAGS  := $(shell sst-config --ELEMENT_LDFLAGS)

SRCS := segmented_trace_endpoint.cc
OBJS := $(SRCS:.cc=.o)

lib$(LIB).so: $(OBJS)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) -o $@ $(OBJS)

%.o: %.cc $(wildcard *.h)
	$(CXX) $(CXXFLAGS) -c $< -o $@

install: lib$(LIB).so
	mkdir -p $(INSTALL_DIR)
	cp lib$(LIB).so $(INSTALL_DIR)/

clean-objects:
	rm -f $(OBJS)

clean: clean-objects
	rm -f lib$(LIB).so

.PHONY: install clean clean-objects
