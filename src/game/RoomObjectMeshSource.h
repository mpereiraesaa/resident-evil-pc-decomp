// Port addition: optional room-object visual identity. No original globals.
#pragma once
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace RoomObjectMesh {
struct Ticket {
    uint32_t generation = 0, serial = 0;
    uint32_t animation = 0, part = 0;
};

// This registry owns identities only, never room or animation memory. Raw RDT
// bytes are inspected before pointer/texture relocation modifies them.
class Sources {
public:
    void Invalidate(); // also called before a failed/new room load
    bool RegisterRaw(const void* bytes, size_t size, uint32_t base,
                     unsigned stage, unsigned fileStage, unsigned room, unsigned variant);
    void BindRecord(unsigned slot, uint32_t record);
    void BindAnimation(uint32_t ownerSlot, uint32_t part, uint32_t animation);
    Ticket Capture(uint32_t animation, uint32_t part) const;
    bool IsCurrent(const Ticket& ticket, uint32_t animation, uint32_t part) const;
    bool Resolve(const Ticket& ticket, uint32_t animation, uint32_t part,
                 std::string& key) const;
private:
    struct Part {
        unsigned slot;
        uint32_t address, record;
        std::string key;
    };
    struct Binding { Ticket ticket; size_t partIndex; };
    uint32_t generation = 1, nextSerial = 0;
    bool exhausted = false;
    std::vector<Part> parts;
    std::vector<Binding> bindings;
};

// Bounded to the RDT limit; exposed for identity/tool component verification.
std::string SourceDigest(const void* bytes, size_t size);
}

// Runtime hooks: no source data, object matrix, scheduler or state is changed.
void RoomObjectMesh_BeginLoad();
void RoomObjectMesh_RegisterRaw(const void* bytes, size_t size, unsigned stage,
                                unsigned fileStage, unsigned room, unsigned variant);
void RoomObjectMesh_BindRecord(unsigned slot, const void* record);
