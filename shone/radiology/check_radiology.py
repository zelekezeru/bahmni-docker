#!/usr/bin/env python3
"""Check the image server the way the X-ray computer talks to it.

    echo                        is the server answering?
    worklist                    which orders is the X-ray computer offered?
    send-test --order ORD-12    send a small grey test picture for that order
                                (only for a patient with TEST in the name)
"""
import argparse
import sys

from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid
from pynetdicom import AE
from pynetdicom.sop_class import (ModalityWorklistInformationFind,
                                  SecondaryCaptureImageStorage, Verification)


def connect(args, sop, syntax=None):
    ae = AE(ae_title=args.calling)
    ae.add_requested_context(sop, syntax) if syntax else ae.add_requested_context(sop)
    assoc = ae.associate(args.host, args.port, ae_title=args.called)
    if not assoc.is_established:
        sys.exit(f"FAIL: cannot connect to {args.called} at {args.host}:{args.port}")
    return assoc


def echo(args):
    assoc = connect(args, Verification)
    status = assoc.send_c_echo()
    assoc.release()
    if not status or status.Status != 0:
        sys.exit("FAIL: the server did not answer the test")
    print(f"OK: {args.called} at {args.host}:{args.port} is answering")


def worklist(args, accession=""):
    q = Dataset()
    q.PatientName, q.PatientID, q.PatientBirthDate, q.PatientSex = "", "", "", ""
    q.AccessionNumber, q.StudyInstanceUID, q.RequestedProcedureDescription = accession, "", ""
    step = Dataset()
    step.Modality, step.ScheduledStationAETitle = "", ""
    step.ScheduledProcedureStepStartDate, step.ScheduledProcedureStepDescription = "", ""
    q.ScheduledProcedureStepSequence = [step]
    assoc = connect(args, ModalityWorklistInformationFind)
    rows = [ds for status, ds in assoc.send_c_find(q, ModalityWorklistInformationFind)
            if status and status.Status in (0xFF00, 0xFF01) and ds is not None]
    assoc.release()
    return rows


def show(args):
    rows = worklist(args)
    for ds in rows:
        step = (ds.get("ScheduledProcedureStepSequence") or [Dataset()])[0]
        print(f"{ds.get('AccessionNumber', ''):16} {ds.get('PatientID', ''):12} {str(ds.get('PatientName', '')):30} "
              f"modality={step.get('Modality', '')!s:4} station={step.get('ScheduledStationAETitle', '')!s}")
    print(f"{len(rows)} order(s) on the worklist")


def send_test(args):
    rows = worklist(args, args.order)
    if not rows:
        sys.exit(f"FAIL: order {args.order} is not on the worklist")
    order = rows[0]
    if "TEST" not in str(order.PatientName).upper():
        sys.exit("Refused: send test pictures only for a patient with TEST in the name.")
    ds = Dataset()
    ds.SOPClassUID, ds.SOPInstanceUID = SecondaryCaptureImageStorage, generate_uid()
    ds.StudyInstanceUID, ds.SeriesInstanceUID = order.get("StudyInstanceUID") or generate_uid(), generate_uid()
    for key in ("PatientName", "PatientID", "PatientBirthDate", "PatientSex", "AccessionNumber"):
        setattr(ds, key, order.get(key, ""))
    ds.StudyDescription, ds.Modality, ds.ConversionType = "TEST PICTURE - not an X-ray", "OT", "WSD"
    ds.StudyDate, ds.StudyTime, ds.StudyID, ds.SeriesNumber, ds.InstanceNumber = "", "", "1", "1", "1"
    ds.Rows = ds.Columns = 64
    ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 8, 8, 7, 0
    ds.PixelData = bytes((x // 8 + y // 8) % 2 * 160 + 40 for y in range(64) for x in range(64))
    ds.file_meta = FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    assoc = connect(args, SecondaryCaptureImageStorage, ExplicitVRLittleEndian)
    status = assoc.send_c_store(ds)
    assoc.release()
    if not status or status.Status != 0:
        sys.exit("FAIL: the server did not accept the picture")
    print(f"OK: test picture stored for {args.order}. Open the patient in Bahmni and click the radiology order.")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["echo", "worklist", "send-test"])
    p.add_argument("--order", help="order number, for send-test")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=11112)
    p.add_argument("--called", default="DCM4CHEE")
    p.add_argument("--calling", default="SHONECHECK")
    args = p.parse_args()
    if args.command == "send-test" and not args.order:
        p.error("send-test needs --order")
    {"echo": echo, "worklist": show, "send-test": send_test}[args.command](args)


if __name__ == "__main__":
    main()
