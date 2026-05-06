from dataclasses import dataclass
from parser import Net, Netlist


@dataclass(frozen=True)
class NetDiff:
    new: Net
    old: Net


@dataclass(frozen=True)
class NetlistDiff:
    added: frozenset[Net]
    removed: frozenset[Net]
    changed: frozenset[NetDiff]


def diff_netlists(old: Netlist, new: Netlist) -> NetlistDiff:
    """Returns the NetlidtDiff object from two Netlists."""

    old_nets = {net.name: net for net in old.nets}
    new_nets = {net.name: net for net in new.nets}

    added = frozenset(new_nets[name] for name in new_nets.keys() - old_nets.keys())
    removed = frozenset(old_nets[name] for name in old_nets.keys() - new_nets.keys())
    changed = frozenset(
        NetDiff(old=old_nets[name], new=new_nets[name])
        for name in old_nets.keys() & new_nets.keys()
        if old_nets[name] != new_nets[name]
    )

    return NetlistDiff(added=added, removed=removed, changed=changed)
