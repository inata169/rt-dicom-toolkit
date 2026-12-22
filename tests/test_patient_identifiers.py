"""Synthetic regression cases for change 007."""
import pytest
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

from rt_dicom_toolkit.anonymizer.core import RTDicomAnonymizer
from rt_dicom_toolkit.validator.core import RTDicomValidator


def item(**values):
    ds = Dataset()
    for key, value in values.items():
        setattr(ds, key, value)
    return ds


def identifiers():
    return item(OtherPatientIDs=['SENTINEL', 'SECOND'], OtherPatientNames=['SENTINEL', 'SECOND'],
                OtherPatientIDsSequence=[item(PatientID=x, TypeOfPatientID='TEXT')
                                         for x in ('PRIMARY', 'SENTINEL')],
                PatientBirthName='SENTINEL', PatientMotherBirthName='SENTINEL',
                PatientTelecomInformation='SENTINEL', PatientComments='',
                IssuerOfPatientID='SENTINEL')


@pytest.mark.parametrize('mode', ['full', 'partial'])
def test_remove_at_all_depths(mode, caplog):
    ds = identifiers()
    ds.PatientID = 'PRIMARY'
    ds.PatientName = 'TEST^NAME'
    nested = identifiers()
    nested.PatientID = ds.PatientID
    nested.PatientName = ds.PatientName
    ds.ReferencedStudySequence = [item(), item(ReferencedSeriesSequence=[nested])]
    agent = RTDicomAnonymizer()
    agent.anonymization_level = mode
    changes = agent.anonymize_dicom(ds, agent.get_modified_anonymization_profile(), False)
    assert not set(identifiers().keys()).intersection(e.tag for e in ds.iterall())
    assert ds.ReferencedStudySequence[1].ReferencedSeriesSequence[0] is nested
    assert nested.PatientID == ds.PatientID != 'PRIMARY'
    assert nested.PatientName == ds.PatientName == 'ANONYMOUS'
    assert 'SENTINEL' not in str(changes) + caplog.text


def test_validator_checks_later_items(monkeypatch, tmp_path):
    monkeypatch.setattr('rt_dicom_toolkit.validator.core.DEFAULT_REPORT_DIR', tmp_path)
    validator = RTDicomValidator()
    source = identifiers()
    output = item(ReferencedStudySequence=[item(), identifiers()])
    monkeypatch.setattr(pydicom, 'dcmread', lambda path, **kw: source if path == 'src' else output)
    result = validator.compare_dicom_files('src', 'out')
    for elem in source:
        info = result['must_anonymize'][elem.keyword]
        assert not info['anonymized']
        assert info['paths'] == ['ReferencedStudySequence[1].' + elem.keyword]
    assert 'SENTINEL' not in str(result)
    output.clear()
    assert validator.compare_dicom_files('src', 'out')['must_anonymize']['OtherPatientIDs']['anonymized']


@pytest.mark.parametrize('key, defect', [
    ('PatientName', 'changed_primary'),
    ('PatientName', 'missing'), ('PatientName', 'empty'),
    ('PatientID', 'missing'), ('PatientID', 'empty'),
])
def test_validator_requires_nested_replacement(monkeypatch, tmp_path, key, defect):
    monkeypatch.setattr('rt_dicom_toolkit.validator.core.DEFAULT_REPORT_DIR', tmp_path)
    source = identifiers()
    setattr(source, key, 'SOURCE')
    source.ReferencedStudySequence = [item(), item(**{key: 'SOURCE'})]
    source.add_new((0x0011, 0x1010), 'SQ', [item(**{key: 'SOURCE'})])
    replacement = 'ANONYMOUS' if key == 'PatientName' else 'MAPPED'
    nested = item(**{key: replacement})
    output = item(ReferencedStudySequence=[item(), nested], **{key: replacement})
    monkeypatch.setattr(pydicom, 'dcmread', lambda path, **kw: source if path == 'src' else output)
    validator = RTDicomValidator()
    assert validator.compare_dicom_files('src', 'out')['must_anonymize'][key]['anonymized']
    if defect == 'changed_primary':
        output.PatientName = nested.PatientName = 'SENTINEL'
    elif defect == 'missing':
        delattr(nested, key)
    else:
        setattr(nested, key, '')
    info = validator.compare_dicom_files('src', 'out')['must_anonymize'][key]
    assert not info['anonymized']
    assert info['paths'] == ['ReferencedStudySequence[1].' + key]
    assert 'SOURCE' not in str(info) and 'SENTINEL' not in str(info)


def test_ambiguous_subject_fails_closed():
    ds = item(PatientID='PRIMARY', ReferencedStudySequence=[item(PatientID='SENTINEL')])
    agent = RTDicomAnonymizer()
    with pytest.raises(ValueError) as error:
        agent.anonymize_dicom(ds, agent.get_modified_anonymization_profile())
    assert 'SENTINEL' not in str(error.value)


def reference(ds):
    return item(ReferencedSOPClassUID=ds.SOPClassUID, ReferencedSOPInstanceUID=ds.SOPInstanceUID)


@pytest.mark.parametrize('mode', ['full', 'partial'])
@pytest.mark.parametrize('reverse', [False, True])
def test_linked_round_trip(mode, reverse, tmp_path, monkeypatch):
    study, frame = generate_uid(), generate_uid()
    objects = []
    for modality, storage in [('CT', 'CTImageStorage'), ('CT', 'CTImageStorage'),
                              ('RTSTRUCT', 'RTStructureSetStorage'), ('RTPLAN', 'RTPlanStorage'),
                              ('RTDOSE', 'RTDoseStorage')]:
        ds = identifiers()
        ds.PatientID = 'PRIMARY'
        ds.PatientName = 'TEST^NAME'
        ds.Modality = modality
        ds.SOPClassUID = getattr(pydicom.uid, storage)
        ds.SOPInstanceUID = generate_uid()
        ds.StudyInstanceUID = study
        ds.SeriesInstanceUID = generate_uid()
        ds.FrameOfReferenceUID = frame
        ds.file_meta = FileMetaDataset()
        ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds.file_meta.MediaStorageSOPClassUID = ds.SOPClassUID
        ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
        ds.is_little_endian = True
        ds.is_implicit_VR = False
        objects.append(ds)
    first, second, struct, plan, dose = objects
    second.SeriesInstanceUID = first.SeriesInstanceUID
    for index, image in enumerate([first, second, dose]):
        image.Rows = image.Columns = 2
        image.SamplesPerPixel = 1
        image.PhotometricInterpretation = 'MONOCHROME2'
        image.BitsAllocated = image.BitsStored = 16
        image.HighBit = 15
        image.PixelRepresentation = 0
        image.PixelSpacing = [1, 1]
        image.ImagePositionPatient = [0, 0, index % 2]
        image.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        image.PixelData = bytes([index, 0, 1, 0, 2, 0, 3, 0])
    for ct in (first, second):
        ct.RescaleSlope, ct.RescaleIntercept = 1, -1024
    series = item(SeriesInstanceUID=first.SeriesInstanceUID,
                  ContourImageSequence=[reference(first), reference(second)])
    struct.ReferencedFrameOfReferenceSequence = [item(FrameOfReferenceUID=frame,
        RTReferencedStudySequence=[item(RTReferencedSeriesSequence=[series])])]
    struct.StructureSetROISequence = [item(ROINumber=1, ROIName='SYNTH', ReferencedFrameOfReferenceUID=frame)]
    struct.ROIContourSequence = [item(ReferencedROINumber=1, ContourSequence=[
        item(ContourImageSequence=[reference(first)], ContourData=[0, 0, 0, 1, 0, 0, 1, 1, 0])])]
    plan.ReferencedStructureSetSequence = [reference(struct)]
    plan.BeamSequence = [item(BeamNumber=1, ControlPointSequence=[
        item(ControlPointIndex=i, GantryAngle=90+i, CumulativeMetersetWeight=i,
             BeamLimitingDevicePositionSequence=[item(LeafJawPositions=[-2, 2+i])]) for i in range(2)])]
    plan.FractionGroupSequence = [item(FractionGroupNumber=1, ReferencedBeamSequence=[
        item(ReferencedBeamNumber=1, BeamMeterset=100)])]
    dose.ReferencedRTPlanSequence = [reference(plan)]
    dose.DoseUnits, dose.DoseGridScaling = 'GY', 0.01
    dose.NumberOfFrames, dose.GridFrameOffsetVector = 2, [0, 1]
    dose.PixelData *= 2

    agent = RTDicomAnonymizer()
    agent.anonymization_level = mode
    agent.input_dir, agent.output_dir, agent.log_dir = [tmp_path / k for k in ('in', 'out', 'logs')]
    agent.input_dir.mkdir()
    files = [agent.input_dir / f'{i}.dcm' for i in range(len(objects))]
    for ds, src in zip(objects, files):
        ds.save_as(src, write_like_original=False)
    monkeypatch.setattr('rt_dicom_toolkit.anonymizer.core.find_dicom_files',
                        lambda _: files[::-1] if reverse else files)
    agent.process_directory()
    outputs = [pydicom.dcmread(agent.output_dir / src.name) for src in files]
    assert len({ds.PatientID for ds in outputs}) == 1
    for src, out in zip(files, outputs):
        original = pydicom.dcmread(src)
        assert out.file_meta.MediaStorageSOPInstanceUID == out.SOPInstanceUID
        assert out.file_meta.MediaStorageSOPClassUID == original.SOPClassUID
        assert out.file_meta.TransferSyntaxUID == original.file_meta.TransferSyntaxUID
        assert out.PatientID != original.PatientID and out.PatientName == 'ANONYMOUS'
        for tag in identifiers().keys():
            assert tag not in out
            del original[tag]
        for elem in original.iterall():
            if elem.keyword in ('SOPInstanceUID', 'FrameOfReferenceUID', 'StudyInstanceUID',
                                'SeriesInstanceUID', 'ReferencedSOPInstanceUID', 'ReferencedFrameOfReferenceUID'):
                elem.value = agent.uid_map[elem.value]
        del original.PatientName, original.PatientID, out.PatientName, out.PatientID
        assert original == out
    assert len({ds.SOPInstanceUID for ds in outputs}) == len(outputs)
    for path in agent.log_dir.iterdir():
        assert b'SENTINEL' not in path.read_bytes()
